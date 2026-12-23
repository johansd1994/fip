"""Injuries and match detail into silver on football_test. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_details import (
    DETAIL_PARSERS,
    ApiFootballInjuryParser,
)
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from src.config.settings import Settings
from src.pipelines.transformation import cli
from tests.database_name import require_test_database
from tests.detail_rows import (
    event,
    injury,
    lineup,
    player_stats,
    stats,
    team_players,
)
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated football_test)
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
ROWS = (
    "silver.injury_observations",
    "silver.fixture_lineups",
    "silver.fixture_events",
    "silver.fixture_statistics",
    "silver.player_statistics",
)
TABLES = (
    "silver.players",
    "silver.player_names",
    "silver.player_external_ids",
    "silver.snapshots",
    *ROWS,
    "metadata.coverage",
    "metadata.mapping_reviews",
    "bronze.quarantine",
)
CLEAN = (
    "TRUNCATE silver.players, silver.teams, silver.leagues, silver.venues, "
    "bronze.raw_payloads, metadata.ingestion_runs RESTART IDENTITY CASCADE"
)


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    require_test_database(engine.url.database)

    def clean():
        with engine.begin() as connection:
            connection.execute(text(CLEAN))

    clean()
    yield engine
    clean()


def query(engine, statement):
    with engine.connect() as connection:
        return connection.execute(text(statement)).mappings().all()


def counts(engine):
    return {t: query(engine, f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in TABLES}


def save(engine, endpoint, params, rows, days=0, stored=True):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    payload = RawPayload(
        "api_football",
        endpoint,
        params,
        NOW + timedelta(days=days),
        PayloadSource.API,
        len(rows),
        list(rows),
    )
    assert store.save(run_id, payload) is stored


def detail(engine, kind, *rows, days=0, fixture=1000, stored=True):
    save(engine, f"fixtures/{kind}", {"fixture": fixture}, rows, days, stored)


def injuries(engine, *rows, days=0):
    save(engine, "injuries", {"league": 39, "season": 2024}, rows, days)


def transform(engine, *parsers):
    return TransformPayloads(
        PostgresRawPayloadStore(engine),
        PostgresSnapshotStore(engine),
        parsers or (ApiFootballInjuryParser(), *DETAIL_PARSERS),
    ).execute("api_football", "transform details")


@pytest.fixture
def season(engine):
    save(
        engine,
        "fixtures",
        {"league": 39, "season": 2024},
        [fixture_row(), fixture_row(1001, home=3, away=4)],
    )
    TransformPayloads(
        PostgresRawPayloadStore(engine),
        PostgresSilverStore(engine),
        (ApiFootballFixtureParser(),),
    ).execute("api_football", "transform fixtures")
    return engine


def every_kind(engine, days=0):
    injuries(
        engine,
        injury(10, reason="Knee"),
        injury(10, reason="Suspended"),
        injury(30, fixture=1001, team=3),
        days=days,
    )
    detail(engine, "events", event(10, kind="subst", assist=11), days=days)
    detail(engine, "statistics", stats(1, Fouls=0), stats(2, Fouls=None), days=days)
    detail(engine, "lineups", lineup(1), lineup(2, (20,), (21,)), days=days)
    away = team_players(2, player_stats(20))
    detail(engine, "players", team_players(1), away, days=days)


def test_every_kind_is_published_and_a_replay_changes_nothing(season):
    every_kind(season)
    first = transform(season)
    assert (first.payloads, first.quarantined, first.created) == (5, 0, 5)
    found = counts(season)
    assert found["silver.injury_observations"] == 3
    assert found["silver.fixture_lineups"] == 4
    assert found["silver.fixture_events"] == 1
    assert found["silver.fixture_statistics"] == 2
    assert found["silver.players"] == 5 and found["silver.snapshots"] == 5
    assert first.added == sum(found[t] for t in ROWS)
    second = transform(season)
    assert (second.payloads, second.added) == (0, 0)
    assert counts(season) == found


def test_the_same_content_in_a_new_payload_adds_no_rows(season):
    injuries(season, injury(10), injury(11))
    transform(season)
    before = counts(season)
    # Different bytes, same normalised content.
    injuries(season, injury(11), injury(10), days=1)
    assert transform(season).added == 0
    # Lineage and the dated coverage row are all that grow.
    assert counts(season) == before | {"silver.snapshots": 2, "metadata.coverage": 2}
    current = query(season, "SELECT * FROM silver.current_injury_observations")
    assert len(current) == 2
    assert {r["available_at"] for r in current} == {NOW + timedelta(days=1)}
    assert {r["observed_at"] for r in current} == {NOW + timedelta(days=1)}
    assert {r["reported_at"] for r in current} == {None}


def players_in(engine, view):
    return sorted(
        r["external_id"]
        for r in query(
            engine,
            f"SELECT x.external_id FROM silver.{view} v "
            "JOIN silver.player_external_ids x USING (player_id)",
        )
    )


def test_a_correction_drops_rows_from_current_and_keeps_history(season):
    injuries(season, injury(10), injury(11))
    detail(season, "events", event(10), event(12, elapsed=20))
    transform(season)
    injuries(season, injury(10), days=1)
    detail(season, "events", event(10), days=1)
    transform(season)
    assert players_in(season, "current_injury_observations") == ["10"]
    assert players_in(season, "current_fixture_events") == ["10"]
    assert counts(season)["silver.injury_observations"] == 3
    assert counts(season)["silver.fixture_events"] == 3


def test_a_correction_to_nothing_empties_the_current_events(season):
    detail(season, "events", event(10))
    detail(season, "events", days=1)
    transform(season)
    assert players_in(season, "current_fixture_events") == []
    assert counts(season)["silver.fixture_events"] == 1


def test_a_late_older_snapshot_is_history_only(season):
    injuries(season, injury(10), days=5)
    transform(season)
    injuries(season, injury(11))
    transform(season)
    injuries(season, injury(10), injury(12), days=2)
    transform(season)
    assert players_in(season, "current_injury_observations") == ["10"]
    assert counts(season)["silver.injury_observations"] == 4


def test_a_late_snapshot_between_two_equal_ones(season):
    injuries(season, injury(10))
    injuries(season, injury(10) | {"extra": 1}, days=2)
    transform(season)
    injuries(season, injury(11), days=1)
    transform(season)
    assert players_in(season, "current_injury_observations") == ["10"]


def test_unknown_fixtures_are_quarantined_and_none_is_created(season):
    injuries(season, injury(10), injury(11, fixture=999))
    detail(season, "events", event(10), fixture=999)
    report = transform(season)
    assert report.quarantined == 2
    assert counts(season)["silver.injury_observations"] == 1
    assert counts(season)["silver.fixture_events"] == 0
    found = query(season, "SELECT row_index, rule_id FROM bronze.quarantine")
    assert sorted((r["row_index"] or 0, r["rule_id"]) for r in found) == [
        (0, "DQ01"),
        (1, "DQ01"),
    ]
    assert len(query(season, "SELECT * FROM silver.fixtures")) == 2
    # Nothing valid: no snapshot that could hide an earlier one.
    assert counts(season)["silver.snapshots"] == 1


def test_a_wrong_team_rejects_the_row_or_the_whole_detail(season):
    injuries(season, injury(10), injury(11, team=3))
    detail(season, "lineups", lineup(1), lineup(3, (20,), (21,)))
    report = transform(season)
    assert report.quarantined == 2
    assert counts(season)["silver.injury_observations"] == 1
    assert counts(season)["silver.fixture_lineups"] == 0
    assert counts(season)["silver.players"] == 1


def test_values_keep_null_zero_and_units(season):
    detail(
        season,
        "statistics",
        stats(1, **{"Ball Possession": "58%", "Red Cards": None}),
        stats(2, **{"Red Cards": 0, "expected_goals": "1.84"}),
    )
    transform(season)
    found = query(
        season, "SELECT * FROM silver.current_fixture_statistics ORDER BY row_no"
    )
    assert [(r["stat_code"], r["value"], r["unit"]) for r in found] == [
        ("ball_possession", Decimal("58"), "percent"),
        ("red_cards", None, "count"),
        ("red_cards", Decimal("0"), "count"),
        ("expected_goals", Decimal("1.84"), "goals"),
    ]


def test_substitution_roles_are_stored(season):
    detail(season, "events", event(10, kind="subst", assist=11), event(12, assist=13))
    transform(season)
    found = query(season, "SELECT * FROM silver.fixture_events ORDER BY row_no")
    assert [r["related_role"] for r in found] == ["player_in", "assist"]


def test_only_full_names_open_a_review_and_nothing_is_merged(season):
    injuries(
        season,
        injury(10, name="J. Doe"),
        injury(11, name="J. Doe"),
        injury(12, name="John Roe"),
        injury(13, name="john roe"),
    )
    report = transform(season)
    assert report.mapping_reviews == 1 and counts(season)["silver.players"] == 4
    [review] = query(season, "SELECT * FROM metadata.mapping_reviews")
    assert (review["entity_type"], review["normalized_name"]) == ("player", "john roe")


def test_one_player_id_with_two_names_is_one_player(season):
    injuries(season, injury(10, name="J. Doe"))
    detail(season, "events", event(10))
    transform(season)
    assert counts(season)["silver.players"] == 1
    assert counts(season)["silver.player_names"] == 2


def test_an_unknown_stat_code_is_stored_with_a_warning(season):
    detail(season, "statistics", stats(1, **{"Moon Phase": 3}), stats(2, Fouls=1))
    report = transform(season)
    assert (report.warnings, report.quarantined) == (1, 0)
    assert counts(season)["silver.fixture_statistics"] == 2
    [quality] = query(
        season,
        "SELECT * FROM metadata.data_quality_results WHERE rule_id = 'DQ_CODE'",
    )
    assert (quality["failed"], quality["checked"]) == (1, 2)


def test_coverage_is_fixtures_with_data_over_all_fixtures(season):
    every_kind(season)
    transform(season)
    found = query(season, "SELECT * FROM metadata.coverage")
    assert {
        r["capability"]: (r["fixtures_covered"], r["fixtures_total"]) for r in found
    } == {
        "injuries": (2, 2),
        "events": (1, 2),
        "statistics": (1, 2),
        "lineups": (1, 2),
        "players": (1, 2),
    }
    assert {r["provider"] for r in found} == {"api_football"}


def test_a_failure_mid_payload_leaves_nothing(season, monkeypatch):
    injuries(season, injury(10))

    def explode(*args, **kwargs):
        raise RuntimeError("synthetic")

    with monkeypatch.context() as patch:
        patch.setattr(PostgresSnapshotStore, "_checkpoint", explode)
        with pytest.raises(RuntimeError):
            transform(season)
    assert set(counts(season).values()) == {0}
    assert transform(season).added == 1


def test_concurrent_runs_do_not_duplicate(season):
    for day in range(4):
        injuries(season, *[injury(n) for n in range(10, 60 + day)], days=day)
    barrier = Barrier(3, timeout=10)

    def run(_):
        barrier.wait()
        return transform(season)

    with ThreadPoolExecutor(3) as pool:
        reports = list(pool.map(run, range(3)))
    assert sum(r.payloads for r in reports) == 4
    assert sum(r.created for r in reports) == 53
    assert counts(season)["silver.players"] == 53
    assert counts(season)["silver.injury_observations"] == 206


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE silver.fixture_statistics SET value = -1",
        "UPDATE silver.fixture_events SET related_role = NULL",
        "UPDATE silver.fixture_events SET related_role = 'bogus'",
        "UPDATE silver.fixture_lineups SET player_id = 999",
        "UPDATE silver.snapshots SET fixture_id = NULL",
        "UPDATE silver.injury_observations SET reported_at = now()",
        "INSERT INTO silver.fixture_lineups SELECT * FROM silver.fixture_lineups",
        "UPDATE metadata.coverage SET fixtures_covered = fixtures_total + 1",
    ],
)
def test_constraints(season, statement):
    every_kind(season)
    transform(season)
    with pytest.raises(IntegrityError), season.begin() as connection:
        connection.execute(text(statement))


def test_cli_all_runs_the_three_steps_in_order(engine, capsys):
    save(engine, "fixtures", {"league": 39, "season": 2024}, [fixture_row()])
    every_kind(engine)
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    # The injury for fixture 1001 has no silver fixture here.
    assert cli.main(["all"], settings=settings) == 1
    output = capsys.readouterr().out
    first, second, third = (
        output.index(label) for label in ("Calendarios:", "Lesiones:", "Detalle:")
    )
    assert first < second < third
    assert cli.main(["details"], settings=settings) == 0
    assert cli.main(["injuries"], settings=settings) == 0


def test_migration_down_and_up(season, database):  # noqa: F811
    config = database[1]
    injuries(season, injury(10, name="John Roe"), injury(11, name="John Roe"))
    transform(season)

    def state():
        inspector = inspect(season)
        return (
            inspector.has_table("players", schema="silver"),
            inspector.has_table("coverage", schema="metadata"),
            inspector.has_table("fixtures", schema="silver"),
        )

    command.downgrade(config, "0004")
    assert state() == (False, False, True)
    command.upgrade(config, "head")
    assert state() == (True, True, True)
    # The downgrade forgot the checkpoints, so the payload is published again.
    assert transform(season).added == 2


def empty_teams(kind):
    lists = {
        "statistics": {"statistics": []},
        "lineups": {"startXI": [], "substitutes": []},
        "players": {"players": []},
    }[kind]
    return [{"team": {"id": team}} | lists for team in (1, 2)]


@pytest.mark.parametrize("kind", ["statistics", "lineups", "players"])
def test_an_all_empty_detail_is_rejected_and_hides_nothing(season, kind):
    every_kind(season)
    transform(season)
    view = {
        "statistics": "current_fixture_statistics",
        "lineups": "current_fixture_lineups",
        "players": "current_player_statistics",
    }[kind]
    current = f"SELECT * FROM silver.{view} ORDER BY row_no"
    before, found = query(season, current), counts(season)
    detail(season, kind, *empty_teams(kind), days=1)
    # A fixture with nothing but the empty payload is not covered either.
    detail(season, kind, *empty_teams(kind), fixture=1001, days=1)
    report = transform(season)
    assert (report.added, report.quarantined) == (0, 2)
    assert query(season, current) == before
    assert counts(season) == found | {"bronze.quarantine": 2}
    assert {
        r["rule_id"] for r in query(season, "SELECT rule_id FROM bronze.quarantine")
    } == {"DQ03"}


def partial_detail(kind, variant):
    """Team 1 is usable; team 2 is empty, absent or has only rejected rows."""
    full, rejected = {
        "statistics": (stats(1, Fouls=9), stats(2, Fouls=-1)),
        "lineups": (lineup(1, (12,), ()), lineup(2, (0,), ())),
        "players": (
            team_players(1, player_stats(12)),
            team_players(2, player_stats(0)),
        ),
    }[kind]
    other = {"empty": [empty_teams(kind)[1]], "absent": [], "rejected": [rejected]}
    return [full, *other[variant]]


@pytest.mark.parametrize("variant", ["empty", "absent", "rejected"])
@pytest.mark.parametrize("kind", ["statistics", "lineups", "players"])
def test_a_partial_detail_does_not_replace_a_complete_one(season, kind, variant):
    every_kind(season)
    transform(season)
    view = {
        "statistics": "current_fixture_statistics",
        "lineups": "current_fixture_lineups",
        "players": "current_player_statistics",
    }[kind]
    current = f"SELECT * FROM silver.{view} ORDER BY row_no"
    coverage = "SELECT * FROM metadata.coverage ORDER BY capability, observed_at"
    before, covered = query(season, current), query(season, coverage)
    found = counts(season)
    detail(season, kind, *partial_detail(kind, variant), days=1)
    report = transform(season)
    assert report.added == 0 and report.created == 0
    assert query(season, current) == before
    assert query(season, coverage) == covered
    quarantined = query(season, "SELECT * FROM bronze.quarantine")
    assert [r["rule_id"] for r in quarantined if r["row_index"] is None] == ["DQ03"]
    assert counts(season) == found | {"bronze.quarantine": len(quarantined)}


def test_events_and_injuries_of_one_team_are_published(season):
    injuries(season, injury(10))
    detail(season, "events", event(10))
    report = transform(season)
    assert (report.added, report.quarantined) == (2, 0)


def test_a_late_detail_after_a_discarded_repeat_is_not_current(season):
    detail(season, "events", event(10))
    detail(season, "events", event(10), days=3, stored=False)
    transform(season)
    detail(season, "events", event(12), days=1)
    transform(season)
    assert players_in(season, "current_fixture_events") == ["10"]
    [current] = query(season, "SELECT * FROM silver.current_fixture_events")
    assert current["observed_at"] == NOW + timedelta(days=3)
    assert counts(season)["silver.snapshots"] == 3


def test_content_that_returns_is_current_again_without_new_rows(season):
    detail(season, "events", event(10))
    detail(season, "events", event(12), days=1)
    detail(season, "events", event(10), days=2)
    assert transform(season).added == 2
    assert players_in(season, "current_fixture_events") == ["10"]
    assert counts(season)["silver.fixture_events"] == 2
    assert counts(season)["silver.snapshots"] == 3
    [current] = query(season, "SELECT * FROM silver.current_fixture_events")
    assert current["observed_at"] == NOW + timedelta(days=2)
