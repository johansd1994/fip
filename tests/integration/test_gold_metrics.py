"""gold.team_match_metrics on a test database. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_details import DETAIL_PARSERS
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from src.config.settings import Settings
from src.pipelines.transformation import cli
from tests.database_name import require_test_database
from tests.detail_rows import stats
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
CLEAN = (
    "TRUNCATE silver.players, silver.teams, silver.leagues, silver.venues, "
    "bronze.raw_payloads, metadata.ingestion_runs RESTART IDENTITY CASCADE"
)
ROWS = "SELECT * FROM gold.team_match_metrics ORDER BY fixture_id, is_home DESC"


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


def save(engine, endpoint, params, rows, days=0):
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
    assert store.save(run_id, payload)


def publish(engine, store, parsers):
    TransformPayloads(PostgresRawPayloadStore(engine), store(engine), parsers).execute(
        "api_football", "synthetic"
    )


def calendar(engine, *rows, days=0, league=39, season=2023):
    params = {"league": league, "season": season}
    for row in rows:
        row["league"] |= {"id": league, "season": season}
    save(engine, "fixtures", params, rows, days)
    publish(engine, PostgresSilverStore, (ApiFootballFixtureParser(),))


def statistics(engine, *teams, fixture=1000):
    save(engine, "fixtures/statistics", {"fixture": fixture}, teams)
    publish(engine, PostgresSnapshotStore, DETAIL_PARSERS)


def test_one_row_per_team_with_the_90_minute_result(engine):
    calendar(
        engine,
        fixture_row(status="AET", fulltime=(1, 1), extratime=(1, 0)),
        fixture_row(1001, home=3, away=4, fulltime=(0, 2)),
        fixture_row(1002, home=5, away=6, status="NS", fulltime=(None, None)),
        fixture_row(1003, home=7, away=8, status="AWD", fulltime=(3, 0)),
    )
    statistics(
        engine,
        stats(1, **{"Total Shots": 10, "expected_goals": "1.25"}),
        stats(2, **{"Total Shots": 0, "expected_goals": None}),
    )
    assert astuple(refresh_team_match_metrics(engine)) == (4, 0, 0)
    found = query(engine, ROWS)
    columns = ("is_home", "goals_for", "goals_against", "points", "revision_no")
    assert [tuple(r[c] for c in columns) for r in found] == [
        (True, 1, 1, 1, 1),  # extra time does not count
        (False, 1, 1, 1, 1),
        (True, 0, 2, 0, 1),
        (False, 2, 0, 3, 1),
    ]
    assert [(r["shots"], r["xg"], r["xg_provider"]) for r in found] == [
        (10, Decimal("1.25"), "api_football"),
        (0, None, None),
        (None, None, None),
        (None, None, None),
    ]
    assert {r["metric_version"] for r in found} == {"team_match_metrics-1"}


def test_a_second_run_writes_nothing_and_a_correction_updates(engine):
    calendar(engine, fixture_row(), fixture_row(1001, home=3, away=4))
    refresh_team_match_metrics(engine)
    stamp = "SELECT *, xmin::text AS written FROM gold.team_match_metrics ORDER BY 1, 2"
    before = query(engine, stamp)
    assert astuple(refresh_team_match_metrics(engine)) == (0, 0, 0)
    assert query(engine, stamp) == before
    calendar(engine, fixture_row(fulltime=(2, 2)), days=1)
    assert astuple(refresh_team_match_metrics(engine)) == (0, 2, 0)
    found = query(engine, ROWS)
    assert [(r["goals_for"], r["points"], r["revision_no"]) for r in found[:2]] == [
        (2, 1, 2),
        (2, 1, 2),
    ]
    assert query(engine, stamp)[2:] == before[2:]


def test_swapped_home_and_away_teams_are_rebuilt(engine):
    calendar(engine, fixture_row(1000, fulltime=(2, 1)))
    refresh_team_match_metrics(engine)
    [home, away] = query(engine, ROWS)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE silver.fixtures SET home_team_id = away_team_id, "
                "away_team_id = home_team_id"
            )
        )
    refresh_team_match_metrics(engine)
    [new_home, new_away] = query(engine, ROWS)
    assert (new_home["team_id"], new_away["team_id"]) == (
        away["team_id"],
        home["team_id"],
    )
    assert (new_home["goals_for"], new_away["goals_for"]) == (2, 1)
    assert astuple(refresh_team_match_metrics(engine)) == (0, 0, 0)


def test_a_match_that_stops_being_finished_loses_its_rows(engine):
    calendar(engine, fixture_row())
    refresh_team_match_metrics(engine)
    calendar(engine, fixture_row(status="AWD"), days=1)
    assert astuple(refresh_team_match_metrics(engine)) == (0, 0, 2)
    assert query(engine, ROWS) == []


def test_concurrent_runs_do_not_duplicate(engine):
    calendar(engine, *[fixture_row(n) for n in range(1000, 1050)])
    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(refresh_team_match_metrics, [engine] * 3))
    assert sorted(report.inserted for report in done) == [0, 0, 100]


@pytest.mark.parametrize(
    "change",
    [
        "goals_for = -1",
        "points = 2",
        "points = 0",
        "shots = -1",
        "xg = 1",
        "is_home = NOT is_home",
        "team_id = 999",
        "revision_no = 9",
    ],
)
def test_constraints(engine, change):
    calendar(engine, fixture_row())
    refresh_team_match_metrics(engine)
    statement = f"UPDATE gold.team_match_metrics SET {change} WHERE is_home"
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text(statement))


def test_cli_metrics(engine, capsys):
    calendar(engine, fixture_row())
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    assert cli.main(["metrics"], settings=settings) == 0
    assert "Filas creadas: 2." in capsys.readouterr().out
    assert cli.main(["all"], settings=settings) == 0
    assert "Filas creadas: 0." in capsys.readouterr().out


def test_migration_down_and_up(database):  # noqa: F811
    engine, config = database

    def state():
        inspector = inspect(engine)
        return (
            "gold" in inspector.get_schema_names(),
            inspector.has_table("fixtures", schema="silver"),
        )

    command.downgrade(config, "0007")
    assert state() == (False, True)
    command.upgrade(config, "head")
    assert state() == (True, True)
