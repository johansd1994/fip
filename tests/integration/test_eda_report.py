"""The EDA report on a test database. All data is synthetic."""

import hashlib
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from src.adapters.db.eda_queries import open_results, read_only
from src.adapters.db.gold_store import refresh_team_match_metrics
from src.config.settings import Settings
from src.pipelines.reporting import cli
from src.pipelines.reporting.report import write_report
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: clean test database)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration


def seed(engine, sealed=(7, 7)):  # noqa: F811
    for season in (2022, 2023, 2024):
        score = sealed if season == 2024 else (2, 1)
        base = season * 100
        calendar(
            engine,
            fixture_row(base, fulltime=score, kickoff=f"{season}-08-06T14:00:00+00:00"),
            fixture_row(
                base + 1,
                home=3,
                away=4,
                fulltime=score,
                kickoff=f"{season}-09-10T14:00:00+00:00",
            ),
            fixture_row(
                base + 2,
                home=2,
                away=1,
                fulltime=score,
                status="NS" if season == 2022 else "FT",
                round_name="Relegation Round",
            ),
            season=season,
        )
        calendar(
            engine,
            fixture_row(
                base + 3,
                status="PEN",
                fulltime=score,
                extratime=(0, 0),
                penalty=(5, 4),
                round_name="Final",
            ),
            league=2,
            season=season,
        )
    refresh_team_match_metrics(engine)


def files(out):
    return {p.name: p.read_bytes() for p in out.iterdir() if p.name != "manifest.json"}


def test_two_runs_give_the_same_hashes(engine, tmp_path):  # noqa: F811
    seed(engine)
    first = write_report(engine, tmp_path / "a")
    second = write_report(engine, tmp_path / "b")
    assert first["content"] == second["content"]
    assert first["content_sha256"] == second["content_sha256"]
    assert files(tmp_path / "a") == files(tmp_path / "b")
    stored = json.loads((tmp_path / "a" / "manifest.json").read_text("utf-8"))
    assert stored == first and "generated_at" not in stored["content"]
    content = stored["content"]
    assert content["seed"] == 42
    assert content["metric_version"] == "team_match_metrics-1"
    assert {"commit", "dirty"} <= content["git"].keys()
    assert content["cohort"]["sealed_seasons"] == ["2024"]
    assert content["sql"] and all(len(h) == 64 for h in content["sql"].values())
    assert len(content["source"]["payloads_sha256"]) == 64
    assert content["counts"]["fixtures"] == 12
    assert content["counts"]["open_results"] == 7
    outputs = files(tmp_path / "a")
    assert content["outputs"] == {
        name: hashlib.sha256(data).hexdigest() for name, data in outputs.items()
    }
    assert "report.md" in outputs
    assert sum(name.endswith(".png") for name in outputs) == 4


def test_sealed_results_cannot_change_the_report(engine, tmp_path):  # noqa: F811
    seed(engine, sealed=(7, 7))
    first = write_report(engine, tmp_path / "a")
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE silver.players, silver.teams, silver.leagues, silver.venues, "
                "bronze.raw_payloads, metadata.ingestion_runs RESTART IDENTITY CASCADE"
            )
        )
    seed(engine, sealed=(0, 3))
    second = write_report(engine, tmp_path / "b")
    assert files(tmp_path / "a") == files(tmp_path / "b")
    assert first["content"]["counts"] == second["content"]["counts"]
    assert first["content"]["source"] != second["content"]["source"]


def test_the_result_query_returns_open_seasons_only(engine):  # noqa: F811
    seed(engine)
    with read_only(engine) as connection:
        found = open_results(connection)
    assert {m.season for m in found} == {"2022", "2023"}
    assert {(m.home_goals, m.away_goals) for m in found} == {(2, 1)}
    assert len(found) == 7  # the unplayed one has no result


def test_the_report_says_what_it_covers(engine, tmp_path):  # noqa: F811
    seed(engine)
    write_report(engine, tmp_path)
    report = (tmp_path / "report.md").read_text("utf-8")
    for expected in (
        "API-Football",
        "2026-01-10",
        "Tiros de ambos equipos en 0 de 12 partidos y xG en 0",
        "fecha de publicación",
        "antes de sellar",
        "sellada",
        "Premier League",
        "PEN",
        "Poisson",
    ):
        assert expected in report
    assert "Club " not in report and "Ground " not in report


def test_an_interrupted_run_leaves_no_manifest(engine, tmp_path):  # noqa: F811
    seed(engine)
    write_report(engine, tmp_path)
    chart = tmp_path / "goals_by_month.png"
    chart.unlink()
    chart.mkdir()  # writing the last chart fails
    with pytest.raises(OSError):
        write_report(engine, tmp_path)
    assert not (tmp_path / "manifest.json").exists()


def test_the_report_transaction_is_read_only(engine):  # noqa: F811
    with pytest.raises(DBAPIError), read_only(engine) as connection:
        connection.execute(text("DELETE FROM gold.team_match_metrics"))


def test_cli(engine, tmp_path, capsys):  # noqa: F811
    seed(engine)
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    arguments = ["eda", "--out", str(tmp_path)]
    assert cli.main(arguments, settings=settings) == 0
    assert "Reporte generado" in capsys.readouterr().out
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE gold.team_match_metrics"))
    assert cli.main(arguments, settings=settings) == 1
    assert "metrics" in capsys.readouterr().err
