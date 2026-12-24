"""gold.match_features and the dataset on a test database. All data is synthetic."""

import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from sqlalchemy import inspect, text

from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import read_inputs
from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.api_football_details import (
    DETAIL_PARSERS,
    ApiFootballInjuryParser,
)
from src.config.settings import Settings
from src.pipelines.features import cli
from src.pipelines.features.build import (
    build_features_table,
    build_rows,
    load_schema,
)
from src.pipelines.features.dataset import (
    MetricsOutOfDate,
    StaleFeatures,
    write_dataset,
)
from tests.detail_rows import injury, lineup, stats
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    CLEAN,
    calendar,
    engine,  # noqa: F401  (fixture: clean test database)
    publish,
    query,
    save,
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration

ROWS = (
    'SELECT fixture_id, snapshot_no, cutoff, input_hash, "values", xmin::text AS tx '
    "FROM gold.match_features ORDER BY fixture_id, snapshot_no"
)
ROUNDS = 12


def kickoff(season, week, hour=14):
    return (
        datetime(season, 8, 6, hour, tzinfo=UTC) + timedelta(weeks=week)
    ).isoformat()


def league_rows(season, last=(2, 1)):
    rows = []
    for week in range(ROUNDS):
        for n, (home, away) in enumerate(((1, 2), (3, 4))):
            if week % 2:
                home, away = away, home
            score = last if (week, n) == (ROUNDS - 1, 0) else (week % 3, 1)
            rows.append(
                fixture_row(
                    season * 100 + 2 * week + n,
                    home=home,
                    away=away,
                    fulltime=score,
                    kickoff=kickoff(season, week),
                )
            )
    return rows


def postponed(season=2023, week=ROUNDS, days=0, engine=None):  # noqa: F811
    row = fixture_row(
        season * 100 + 99,
        status="NS",
        fulltime=(None, None),
        kickoff=kickoff(season, week),
    )
    calendar(engine, row, season=season, days=days)


def seed(engine, last=(2, 1), sealed=(2, 1)):  # noqa: F811
    for season in (2022, 2023, 2024):
        score = sealed if season == 2024 else (2, 1)
        rows = league_rows(season, last if season == 2023 else score)
        if season == 2024:
            rows = [
                fixture_row(
                    2024_00 + n,
                    fulltime=sealed,
                    kickoff=kickoff(2024, n),
                )
                for n in range(3)
            ]
        calendar(engine, *rows, season=season)
        cup = fixture_row(
            season * 100 + 50,
            home=1,
            away=9,
            fulltime=(4, 4),
            kickoff=kickoff(season, 8, hour=10),
            round_name="Final",
        )
        calendar(engine, cup, league=2, season=season)
    postponed(engine=engine)
    refresh_team_match_metrics(engine)


def build(engine):  # noqa: F811
    return build_features_table(engine, load_schema())


def dataset(engine, out):  # noqa: F811
    return write_dataset(engine, out, load_schema())


def lines(out):
    with (out / "dataset.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_build_writes_one_row_per_open_league_fixture(engine):  # noqa: F811
    seed(engine)
    report = build(engine)
    assert (report.rows, report.written) == (2 * ROUNDS * 2 + 1,) * 2
    found = query(engine, ROWS)
    assert len(found) == report.rows
    assert {r["snapshot_no"] for r in found} == {1}
    assert set(found[0]["values"]) == set(load_schema().active)
    for row in found:
        assert len(row["input_hash"]) == 64


def test_extra_time_counts_neither_as_form_nor_as_label(engine, tmp_path):  # noqa: F811
    decided_late = fixture_row(
        202200,
        status="AET",
        fulltime=(1, 1),
        extratime=(1, 0),
        kickoff=kickoff(2022, 0),
    )
    calendar(
        engine, decided_late, fixture_row(202201, kickoff=kickoff(2022, 1)), season=2022
    )
    refresh_team_match_metrics(engine)
    build(engine)
    dataset(engine, tmp_path)
    first, second = lines(tmp_path)
    assert (first["result_90"], first["goals_home_90"]) == ("D", "1")
    # A draw costs the home side rating; the extra-time win would have added it.
    assert float(second["home_elo"]) < 1500 < float(second["away_elo"])


def test_a_second_build_writes_nothing(engine):  # noqa: F811
    seed(engine)
    build(engine)
    before = query(engine, ROWS)
    assert build(engine).written == 0
    assert query(engine, ROWS) == before


def test_concurrent_builds_do_not_duplicate(engine):  # noqa: F811
    seed(engine)
    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(build, [engine] * 3))
    assert sorted(report.written for report in done) == [0, 0, 4 * ROUNDS + 1]


def test_a_change_and_back_gives_three_snapshots(engine):  # noqa: F811
    seed(engine)
    build(engine)
    for days, week in ((1, ROUNDS + 1), (2, ROUNDS)):
        postponed(engine=engine, week=week, days=days)
        assert build(engine).written == 1
    changed = query(
        engine,
        "SELECT snapshot_no, cutoff, input_hash FROM gold.match_features "
        "WHERE fixture_id IN (SELECT fixture_id FROM gold.match_features "
        "WHERE snapshot_no > 1) ORDER BY snapshot_no",
    )
    assert [r["snapshot_no"] for r in changed] == [1, 2, 3]
    assert changed[0]["cutoff"] == changed[2]["cutoff"] != changed[1]["cutoff"]
    assert changed[0]["input_hash"] == changed[2]["input_hash"]
    current = query(
        engine,
        "SELECT snapshot_no FROM gold.current_match_features "
        "ORDER BY snapshot_no DESC",
    )
    assert len(current) == 4 * ROUNDS + 1
    assert [r["snapshot_no"] for r in current[:2]] == [3, 1]


def test_the_stored_row_is_what_inference_computes(engine):  # noqa: F811
    seed(engine)
    build(engine)
    with read_only(engine) as connection:
        inputs = read_inputs(connection)
    stored = {r["fixture_id"]: r for r in query(engine, ROWS)}
    for request in inputs.requests[::7]:
        [alone] = build_rows(replace(inputs, requests=[request]), load_schema())
        row = stored[request.fixture_id]
        assert (alone.input_hash, alone.values) == (row["input_hash"], row["values"])


def test_the_sealed_season_is_absent_from_the_repository(engine):  # noqa: F811
    seed(engine)
    with read_only(engine) as connection:
        inputs = read_inputs(connection)
    assert {r.season for r in inputs.revisions} == {"2022", "2023"}
    assert {r.season for r in inputs.requests} == {"2022", "2023"}
    assert {season for _, season in inputs.calendar} == {"2022", "2023"}
    assert {r.league for r in inputs.requests} == {"39"}
    assert any(r.league == "2" and not r.counts_for_form for r in inputs.revisions)


def test_sealed_results_cannot_change_the_dataset(engine, tmp_path):  # noqa: F811
    seed(engine, sealed=(7, 7))
    build(engine)
    first = dataset(engine, tmp_path / "a")
    with engine.begin() as connection:
        connection.execute(text(CLEAN))
    seed(engine, sealed=(0, 3))
    build(engine)
    second = dataset(engine, tmp_path / "b")
    assert first["content"] == second["content"]
    assert (tmp_path / "a" / "dataset.csv").read_bytes() == (
        tmp_path / "b" / "dataset.csv"
    ).read_bytes()


def test_a_changed_later_result_changes_its_label_only(engine, tmp_path):  # noqa: F811
    seed(engine, last=(2, 1))
    build(engine)
    dataset(engine, tmp_path / "a")
    with engine.begin() as connection:
        connection.execute(text(CLEAN))
    seed(engine, last=(0, 9))
    build(engine)
    dataset(engine, tmp_path / "b")
    before, after = lines(tmp_path / "a"), lines(tmp_path / "b")
    changed = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
    [(a, b)] = changed
    assert {k for k in a if a[k] != b[k]} == {
        "result_90",
        "goals_home_90",
        "goals_away_90",
    }


def test_lineups_injuries_and_statistics_change_nothing(engine):  # noqa: F811
    seed(engine)
    build(engine)
    fixture = 202300
    save(
        engine,
        "fixtures/lineups",
        {"fixture": fixture},
        [lineup(1), lineup(2, (20,), (21,))],
    )
    publish(engine, PostgresSnapshotStore, DETAIL_PARSERS)
    save(
        engine,
        "fixtures/statistics",
        {"fixture": fixture},
        [
            stats(1, **{"Total Shots": 30, "expected_goals": "4.0"}),
            stats(2, **{"Total Shots": 2, "expected_goals": "0.1"}),
        ],
    )
    publish(engine, PostgresSnapshotStore, DETAIL_PARSERS)
    hurt = injury(10, fixture=fixture, league=39, season=2023)
    save(engine, "injuries", {"league": 39, "season": 2023}, [hurt])
    publish(engine, PostgresSnapshotStore, (ApiFootballInjuryParser(),))
    for view in ("fixture_lineups", "fixture_statistics", "injury_observations"):
        assert query(engine, f"SELECT 1 FROM silver.current_{view}"), view
    assert build(engine).written == 0


def test_the_dataset_and_its_manifest(engine, tmp_path):  # noqa: F811
    seed(engine)
    build(engine)
    first = dataset(engine, tmp_path / "a")
    second = dataset(engine, tmp_path / "b")
    assert first["content"] == second["content"]
    assert first["content_sha256"] == second["content_sha256"]
    data = (tmp_path / "a" / "dataset.csv").read_bytes()
    assert data == (tmp_path / "b" / "dataset.csv").read_bytes()
    assert b"\r" not in data and b"Club" not in data
    stored = json.loads((tmp_path / "a" / "manifest.json").read_text("utf-8"))
    assert stored == first and "generated_at" not in stored["content"]
    content = stored["content"]
    schema = load_schema()
    found = lines(tmp_path / "a")
    assert list(found[0]) == [
        "fixture_id",
        "league",
        "season",
        "split",
        "kickoff",
        "cutoff",
        *schema.active,
        "result_90",
        "goals_home_90",
        "goals_away_90",
    ]
    assert len(found) == 4 * ROUNDS
    assert found[0]["home_goals_for_avg_5"] == ""
    assert found[0]["kickoff"] == "2022-08-06T14:00:00+00:00"
    assert content["dataset_sha256"] == hashlib.sha256(data).hexdigest()
    assert content["schema_sha256"] == schema.source_sha256
    assert content["feature_version"] == "pre_match-1"
    assert content["metric_version"] == "team_match_metrics-1"
    assert content["seeds"] == []
    assert {"commit", "dirty"} <= content["git"].keys()
    assert content["counts"] == {
        "train": {"39": 2 * ROUNDS},
        "validation": {"39": 2 * ROUNDS},
    }
    assert content["without_result"] == 1
    coverage = content["coverage"]
    assert coverage["home_elo"] == {"train": 1.0, "validation": 1.0}
    assert coverage["home_goals_for_avg_5"]["train"] == pytest.approx(14 / 24)
    assert coverage["home_goals_for_avg_5"]["validation"] == 1.0
    assert content["sufficiency"]["threshold"] == 0.8
    assert content["sufficiency"]["features"]["home_elo"] == "sufficient"
    assert content["sufficiency"]["features"]["home_goals_for_avg_5"] == "exploratory"
    folds = content["folds"]
    assert [f["month"] for f in folds] == ["2023-08", "2023-09", "2023-10"]
    assert sum(f["validation"] for f in folds) == 2 * ROUNDS
    assert folds[0]["train"] == 2 * ROUNDS
    for row in found:
        gh, ga = int(row["goals_home_90"]), int(row["goals_away_90"])
        assert row["result_90"] == ("H" if gh > ga else "A" if ga > gh else "D")


def test_the_dataset_bytes_are_unchanged(engine, tmp_path):  # noqa: F811
    """Frozen before the loading code was shared with the models (sprint 05)."""
    seed(engine)
    build(engine)
    assert dataset(engine, tmp_path)["content"]["dataset_sha256"] == (
        "90ba461ed6b023704d1b58db468693866a382a525fbfd033a8aeda24583836ec"
    )


def test_the_dataset_needs_current_metrics(engine, tmp_path):  # noqa: F811
    seed(engine)
    build(engine)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE gold.team_match_metrics"))
    with pytest.raises(MetricsOutOfDate):
        dataset(engine, tmp_path)
    assert not (tmp_path / "manifest.json").exists()


def test_the_dataset_needs_current_features(engine, tmp_path):  # noqa: F811
    seed(engine)
    with pytest.raises(StaleFeatures):
        dataset(engine, tmp_path)
    build(engine)
    postponed(engine=engine, week=ROUNDS + 1, days=1)
    with pytest.raises(StaleFeatures):
        dataset(engine, tmp_path)


def test_an_interrupted_run_leaves_no_manifest(engine, tmp_path):  # noqa: F811
    seed(engine)
    build(engine)
    dataset(engine, tmp_path)
    (tmp_path / "dataset.csv").unlink()
    (tmp_path / "dataset.csv").mkdir()  # writing the dataset fails
    with pytest.raises(OSError):
        dataset(engine, tmp_path)
    assert not (tmp_path / "manifest.json").exists()


def test_cli(engine, tmp_path, capsys):  # noqa: F811
    seed(engine)
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    out = ["dataset", "--out", str(tmp_path)]
    assert cli.main(out, settings=settings) == 1
    assert "build" in capsys.readouterr().err
    assert cli.main(["build"], settings=settings) == 0
    assert f"Snapshots nuevos: {4 * ROUNDS + 1}." in capsys.readouterr().out
    assert cli.main(out, settings=settings) == 0
    assert "Dataset generado" in capsys.readouterr().out
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE gold.team_match_metrics"))
    assert cli.main(out, settings=settings) == 1
    assert "metrics" in capsys.readouterr().err


def test_migration_down_and_up(database):  # noqa: F811
    migrated, config = database

    def state():
        inspector = inspect(migrated)
        return (
            inspector.has_table("match_features", schema="gold"),
            "current_match_features" in inspector.get_view_names(schema="gold"),
            inspector.has_table("team_match_metrics", schema="gold"),
        )

    command.downgrade(config, "0008")
    assert state() == (False, False, True)
    command.upgrade(config, "head")
    assert state() == (True, True, True)
