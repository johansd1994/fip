"""Migration 0016, the store, the reads and the command. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from time import sleep

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.upcoming_store import (
    PostgresUpcomingSource,
    PostgresUpcomingStore,
)
from src.application.model_registry import promote
from src.config.settings import Settings
from src.domain.upcoming import season_of
from src.pipelines.models import cli, upcoming
from tests.fake_registry import version
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    NOW,
    calendar,
    engine,  # noqa: F401  (fixture: cleaned test database)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import LOSS, clean_registry

pytestmark = pytest.mark.integration

PAIRS = ((1, 2), (3, 4), (1, 3), (4, 2), (4, 1), (2, 3))
PAST = 80  # two matches a week for forty weeks
# External ids: three league matches ahead, a postponed, a started and a cup one.
AHEAD, SECOND, THIRD, POSTPONED, STARTED, CUP = 900, 901, 902, 903, 904, 905


def clock(engine):  # noqa: F811
    with engine.connect() as connection:
        return connection.execute(text("SELECT clock_timestamp()")).scalar_one()


def row(external, kickoff, *, status="NS", score=None, home=1, away=2):
    return fixture_row(
        external,
        home=home,
        away=away,
        status=status,
        kickoff=kickoff.isoformat(),
        goals=score or (None, None),
        fulltime=score or (None, None),
    )


def load(engine, *rows, league=39):  # noqa: F811
    """Stored as observed now: a later load replaces an earlier one."""
    by_season: dict[int, list] = {}
    for found in rows:
        kickoff = datetime.fromisoformat(found["fixture"]["date"])
        by_season.setdefault(season_of(kickoff), []).append(found)
    days = (clock(engine) - NOW) / timedelta(days=1)
    for season, found in by_season.items():
        calendar(engine, *found, days=days, league=league, season=season)


def history(now):
    rows = []
    for n in range(PAST):
        home, away = PAIRS[n % len(PAIRS)]
        kickoff = now - timedelta(weeks=(PAST - n + 1) // 2, hours=n % 2)
        score = ((n * 7 + n // 5) % 4, (n * 3 + n // 7) % 3)
        rows.append(
            row(100 + n, kickoff, status="FT", score=score, home=home, away=away)
        )
    return rows


@pytest.fixture
def seeded(engine):  # noqa: F811
    clean_registry(engine)
    now = clock(engine).replace(microsecond=0)
    ahead = timedelta(days=1)
    load(
        engine,
        *history(now),
        row(AHEAD, now + ahead),
        row(SECOND, now + ahead * 2, home=3, away=4),
        row(THIRD, now + ahead * 9, home=1, away=3),
        row(POSTPONED, now + ahead * 3, status="PST", home=2, away=4),
        row(STARTED, now - timedelta(hours=2), home=4, away=1),
    )
    cup = row(CUP, now + ahead, home=30, away=31)
    cup["league"]["name"] = "League 2"
    load(engine, cup, league=2)
    registry = PostgresModelRegistry(engine)
    registry.add(
        [
            (
                version(
                    "m1-a", family="m1", hyperparameters={"k": 20, "home_advantage": 60}
                ),
                [LOSS],
            ),
            (
                version(
                    "m3-a", family="m3", hyperparameters={"ridge": 3, "half_life": 180}
                ),
                [],
            ),
        ]
    )
    promote(registry, "m1-a", "synthetic", against_rule=True, check=lambda _: None)
    yield engine
    clean_registry(engine)


def ids(engine):  # noqa: F811
    statement = "SELECT external_id, fixture_id FROM silver.fixture_external_ids"
    with engine.connect() as connection:
        return {int(e): f for e, f in connection.execute(text(statement))}


def stored(engine):  # noqa: F811
    statement = "SELECT * FROM ml.upcoming_predictions ORDER BY prediction_id"
    with engine.connect() as connection:
        return connection.execute(text(statement)).mappings().all()


def computed(engine):  # noqa: F811
    return upcoming.compute(PostgresUpcomingSource(engine).read(), code_revision=None)


def write(engine):  # noqa: F811
    found = computed(engine)
    assert PostgresUpcomingStore(engine).append(found.rows) == {}
    return found


def kickoff_of(engine, external):  # noqa: F811
    statement = (
        "SELECT kickoff_at FROM silver.current_fixture_revisions "
        "WHERE fixture_id = :id"
    )
    with engine.connect() as connection:
        return connection.execute(
            text(statement), {"id": ids(engine)[external]}
        ).scalar_one()


def test_only_scheduled_league_matches_of_the_week_are_computed(seeded):
    found = computed(seeded)
    external = ids(seeded)
    assert {r.fixture_id for r in found.rows} == {external[AHEAD], external[SECOND]}
    assert {(s.fixture_id, s.reason) for s in found.skipped} == {
        (external[POSTPONED], "not_scheduled"),
        (external[STARTED], "already_started"),
    }
    assert stored(seeded) == []


def test_stored_rows_keep_what_was_computed(seeded):
    found = write(seeded)
    rows = stored(seeded)
    assert len(rows) == 4
    for saved in rows:
        assert saved["computed_at"] < saved["published_at"] < saved["kickoff_at"]
        assert saved["trained_matches"] == PAST
        assert "low_history" not in saved["warnings"]
    by_key = {(r["fixture_id"], r["version_id"]): r for r in rows}
    for wanted in found.rows:
        saved = by_key[wanted.fixture_id, wanted.version_id]
        assert (saved["p_home"], saved["p_draw"], saved["p_away"]) == (
            wanted.probabilities
        )
        assert saved["score_matrix"] == wanted.matrix
        assert saved["inputs_sha256"] == wanted.inputs_sha256


def test_an_old_unplayed_match_marks_the_league_stale(seeded):
    assert all("stale_results" not in r.warnings for r in computed(seeded).rows)
    load(seeded, row(950, clock(seeded) - timedelta(days=3), home=2, away=1))
    assert all("stale_results" in r.warnings for r in computed(seeded).rows)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"status": "PST"}, "not_scheduled"),
        ({"hours": 5}, "rescheduled"),
        ({"status": "FT", "score": (1, 0)}, "has_result"),
    ],
)
def test_a_match_that_moved_after_the_calculation_is_refused(seeded, change, reason):
    found = computed(seeded)
    kickoff = kickoff_of(seeded, AHEAD) + timedelta(hours=change.pop("hours", 0))
    load(seeded, row(AHEAD, kickoff, **change))
    refused = PostgresUpcomingStore(seeded).append(found.rows)
    assert refused == {ids(seeded)[AHEAD]: reason}
    assert {r["fixture_id"] for r in stored(seeded)} == {ids(seeded)[SECOND]}


def test_a_match_that_starts_before_the_insert_is_refused(seeded):
    soon = clock(seeded) + timedelta(seconds=30)
    load(seeded, row(AHEAD, soon))
    found = computed(seeded)
    fixture_id = ids(seeded)[AHEAD]
    rows = [r for r in found.rows if r.fixture_id == fixture_id]
    assert rows
    # Its kickoff passes between the calculation and the insert.
    past = clock(seeded) + timedelta(seconds=1)
    load(seeded, row(AHEAD, past))
    rows = [replace(r, kickoff_at=kickoff_of(seeded, AHEAD)) for r in rows]
    sleep(1.5)
    refused = PostgresUpcomingStore(seeded).append(rows)
    assert refused == {fixture_id: "already_started"} and stored(seeded) == []


@pytest.mark.parametrize(
    "change",
    [
        {"probabilities": (0.5, 0.3, 0.3)},
        {"probabilities": (float("nan"), 0.5, 0.5)},
        {"baseline": (0.5, 0.3, 0.3)},
        {"expected_goals": (-1.0, 1.0)},
        {"matrix": [[1.0]], "rho": None, "tail": None},
        {"inputs_sha256": "short"},
        {"version_id": "m9-a"},
        {"computed_at": datetime(2100, 1, 1, tzinfo=UTC)},
    ],
)
def test_the_table_refuses_impossible_rows(seeded, change):
    first = computed(seeded).rows[0]
    with pytest.raises(DBAPIError):
        PostgresUpcomingStore(seeded).append([replace(first, **change)])
    assert stored(seeded) == []


def test_the_caller_cannot_choose_when_it_was_published(seeded):
    write(seeded)
    columns = ", ".join(
        c for c in stored(seeded)[0] if c not in ("prediction_id", "published_at")
    )
    values = columns.replace("computed_at", "computed_at - interval '1 second'")
    statement = (
        f"INSERT INTO ml.upcoming_predictions ({columns}, published_at) "
        f"SELECT {values}, '2000-01-01' FROM ml.upcoming_predictions LIMIT 1"
    )
    with seeded.begin() as connection:
        connection.execute(text(statement))
    assert stored(seeded)[-1]["published_at"] > datetime(2001, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("verb", ["UPDATE", "DELETE", "TRUNCATE"])
def test_predictions_are_insert_only(seeded, verb):
    write(seeded)
    statement = {
        "UPDATE": "UPDATE ml.upcoming_predictions SET p_home = p_home",
        "DELETE": "DELETE FROM ml.upcoming_predictions",
        "TRUNCATE": "TRUNCATE ml.upcoming_predictions",
    }[verb]
    with pytest.raises(DBAPIError, match="append-only"):
        with seeded.begin() as connection:
            connection.execute(text(statement))
    assert len(stored(seeded)) == 4


def test_two_writers_at_once_both_add_their_rows(seeded):
    found = [computed(seeded), computed(seeded)]
    barrier = Barrier(2)

    def append(result):
        barrier.wait()
        return PostgresUpcomingStore(seeded).append(result.rows)

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(append, found)) == [{}, {}]
    assert len(stored(seeded)) == 8


def test_the_command_shows_first_and_writes_only_when_asked(seeded, capsys):
    settings = Settings(
        _env_file=None,
        database_url=seeded.url.render_as_string(hide_password=False),
    )
    assert cli.main(["upcoming"], settings=settings) == 0
    printed = capsys.readouterr().out
    assert "Ensayo, no se escribió: 2 partidos" in printed
    assert "Club 1 - Club 2" in printed and "M1 L " in printed
    assert "M3 goles" in printed and "not_scheduled (PST)" in printed
    assert "already_started" in printed
    assert stored(seeded) == []
    assert cli.main(["upcoming", "--write"], settings=settings) == 0
    assert "Guardados: 2 partidos (4 filas)." in capsys.readouterr().out
    assert len(stored(seeded)) == 4


def test_migration_0016_is_reversible_but_keeps_predictions(
    seeded, database  # noqa: F811
):
    config = database[1]
    write(seeded)
    with pytest.raises(RuntimeError, match="upcoming_predictions"):
        command.downgrade(config, "0015")
    clean_registry(seeded)
    command.downgrade(config, "0015")
    tables = set(inspect(seeded).get_table_names(schema="ml"))
    command.upgrade(config, "head")
    assert "upcoming_predictions" not in tables and "predictions" in tables
    assert "upcoming_predictions" in inspect(seeded).get_table_names(schema="ml")
