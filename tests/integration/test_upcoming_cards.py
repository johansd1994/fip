"""Migration 0018, the card store and its command. All data is synthetic."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from time import sleep

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from src.adapters.db.card_store import PostgresCardSource, PostgresCardStore
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.api_football_details import DETAIL_PARSERS
from src.config.settings import Settings
from src.pipelines.cards import cli, upcoming
from tests.detail_rows import lineup, player_stats, team_players
from tests.integration.test_gold_metrics import (
    NOW,
    engine,  # noqa: F401  (fixture: cleaned test database)
    publish,
    save,
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import clean_registry
from tests.integration.test_upcoming import clock, ids, kickoff_of, load, row

pytestmark = pytest.mark.integration

PAIRS = ((1, 2), (3, 4), (1, 3), (4, 2), (4, 1), (2, 3))
PAST = 24
AHEAD, SECOND, STARTED = 900, 901, 904


def sheets(engine, matches, *, unknown=()):  # noqa: F811
    """matches: (external fixture, home, away). The second starter was booked;
    the players in `unknown` played without card data."""
    days = (clock(engine) - NOW) / timedelta(days=1)
    for number, *teams in matches:
        params = {"fixture": number}
        eleven = {t: [t * 100 + n for n in range(11)] for t in teams}
        rows = [lineup(t, starters=eleven[t], substitutes=()) for t in teams]
        save(engine, "fixtures/lineups", params, rows, days)
        rows = [
            team_players(
                t,
                *(
                    player_stats(
                        player,
                        cards=(
                            {"yellow": None, "red": None}
                            if player in unknown
                            else {"yellow": int(n == 1), "red": 0}
                        ),
                    )
                    for n, player in enumerate(eleven[t])
                ),
            )
            for t in teams
        ]
        save(engine, "fixtures/players", params, rows, days)
    publish(engine, PostgresSnapshotStore, DETAIL_PARSERS)


@pytest.fixture
def seeded(engine):  # noqa: F811
    clean_registry(engine)
    now = clock(engine).replace(microsecond=0)
    past, played = [], []
    for n in range(PAST):
        home, away = PAIRS[n % len(PAIRS)]
        kickoff = now - timedelta(weeks=(PAST - n + 1) // 2, hours=n % 2)
        past.append(
            row(100 + n, kickoff, status="FT", score=(1, 0), home=home, away=away)
        )
        played.append((100 + n, home, away))
    ahead = timedelta(days=1)
    load(
        engine,
        *past,
        row(AHEAD, now + ahead),
        row(SECOND, now + ahead * 2, home=3, away=4),
        row(STARTED, now - timedelta(hours=2), home=4, away=1),
    )
    sheets(engine, played)
    yield engine
    clean_registry(engine)


def computed(engine):  # noqa: F811
    return upcoming.compute(PostgresCardSource(engine).read(), code_revision=None)


def write(engine):  # noqa: F811
    found = computed(engine)
    assert PostgresCardStore(engine).append(found.rows) == {}
    return found


def stored(engine):  # noqa: F811
    statement = "SELECT * FROM ml.upcoming_cards ORDER BY card_id"
    with engine.connect() as connection:
        return connection.execute(text(statement)).mappings().all()


def test_one_row_per_match_with_the_whole_eleven(seeded):
    found = write(seeded)
    external = ids(seeded)
    assert {(s.fixture_id, s.reason) for s in found.skipped} == {
        (external[STARTED], "already_started")
    }
    saved = {r["fixture_id"]: r for r in stored(seeded)}
    assert set(saved) == {external[AHEAD], external[SECOND]}
    for wanted in found.rows:
        record = saved[wanted.fixture_id]
        assert record["computed_at"] < record["published_at"] < record["kickoff_at"]
        assert record["forecast_version"] == "c1"
        assert record["home_expected"] == wanted.home.expected_yellows
        assert record["away_mean"] == wanted.away.league_mean
        assert record["red_rate"] == wanted.league_red_rate
        assert record["home_sheet_fixture_id"] == wanted.home.sheet_fixture_id
        assert len(record["home_starters"]) == 11
        assert record["home_starters"][0] == {
            "player_id": wanted.home.starters[0].player_id,
            "probability": wanted.home.starters[0].probability,
            "baseline": wanted.home.starters[0].baseline,
        }
        assert record["inputs_sha256"] == wanted.inputs_sha256


def starter(player, probability=0.1):
    return {"player_id": player, "probability": probability, "baseline": 0.1}


@pytest.mark.parametrize(
    "change",
    [
        "home_expected = 'NaN'",
        "away_mean = -1",
        "red_rate = 2",
        "inputs_sha256 = 'short'",
        "computed_at = '2100-01-01'",
        "home_starters = '{}'",
        "home_starters = '[1]'",
        "home_starters = '[{\"player_id\": 1}]'",
        "home_starters = " '\'[{"player_id": 1, "probability": 2, "baseline": 0.1}]\'',
        "away_starters = "
        '\'[{"player_id": 1, "probability": 0.1, "baseline": 0.1},'
        ' {"player_id": 1, "probability": 0.1, "baseline": 0.1}]\'',
        "home_sheet_fixture_id = NULL, home_sheet_at = NULL",
        "home_sheet_at = NULL",
    ],
)
def test_the_table_refuses_impossible_rows(seeded, change):
    write(seeded)
    copy_row(seeded, {})  # the copy itself is accepted: the change is refused
    changed = dict(part.split(" = ", 1) for part in _assignments(change))
    with pytest.raises(DBAPIError):
        copy_row(seeded, changed)
    assert len(stored(seeded)) == 3


def copy_row(engine, changed):  # noqa: F811
    """Insert the first row again, a second earlier, with the changed columns."""
    columns = [c for c in stored(engine)[0] if c != "card_id"]
    earlier = "computed_at - random() * interval '1 second'"
    values = [changed.get(c, earlier if c == "computed_at" else c) for c in columns]
    statement = (
        f"INSERT INTO ml.upcoming_cards ({', '.join(columns)}) "
        f"SELECT {', '.join(values)} FROM ml.upcoming_cards "
        "ORDER BY card_id LIMIT 1"
    )
    with engine.begin() as connection:
        connection.exec_driver_sql(statement.replace("%", "%%"))


def _assignments(change):
    first, _, rest = change.partition(", home_sheet_at = ")
    return [first, f"home_sheet_at = {rest}"] if rest else [first]


def test_an_eleven_of_twelve_is_refused(seeded):
    first = computed(seeded).rows[0]
    twelve = first.home.starters + (replace(first.home.starters[0], player_id=1),)
    with pytest.raises(DBAPIError):
        PostgresCardStore(seeded).append(
            [replace(first, home=replace(first.home, starters=twelve))]
        )
    assert stored(seeded) == []


def test_the_caller_cannot_choose_when_it_was_published(seeded):
    write(seeded)
    copy_row(seeded, {"published_at": "'2000-01-01'"})
    assert stored(seeded)[-1]["published_at"] > datetime(2001, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE ml.upcoming_cards SET red_rate = red_rate",
        "DELETE FROM ml.upcoming_cards",
        "TRUNCATE ml.upcoming_cards",
    ],
)
def test_forecasts_are_insert_only(seeded, statement):
    write(seeded)
    with pytest.raises(DBAPIError, match="append-only"):
        with seeded.begin() as connection:
            connection.execute(text(statement))
    assert len(stored(seeded)) == 2


def test_a_moved_or_started_match_is_refused(seeded):
    found = computed(seeded)
    external = ids(seeded)
    load(seeded, row(AHEAD, kickoff_of(seeded, AHEAD) + timedelta(hours=5)))
    soon = clock(seeded) + timedelta(seconds=1)
    load(seeded, row(SECOND, soon, home=3, away=4))
    moved = [
        (
            replace(r, kickoff_at=kickoff_of(seeded, SECOND))
            if r.fixture_id == external[SECOND]
            else r
        )
        for r in found.rows
    ]
    sleep(1.5)
    assert PostgresCardStore(seeded).append(moved) == {
        external[AHEAD]: "rescheduled",
        external[SECOND]: "already_started",
    }
    assert stored(seeded) == []


def test_the_migration_reverts_only_while_empty(database, seeded):  # noqa: F811
    config = database[1]
    command.downgrade(config, "0017")
    assert not inspect(seeded).has_table("upcoming_cards", schema="ml")
    command.upgrade(config, "head")
    write(seeded)
    with pytest.raises(RuntimeError, match="holds forecasts"):
        command.downgrade(config, "0017")
    assert len(stored(seeded)) == 2


def test_the_command_shows_first_and_writes_only_when_asked(seeded, capsys):
    settings = Settings(
        _env_file=None,
        database_url=seeded.url.render_as_string(hide_password=False),
    )
    assert cli.main(["upcoming"], settings=settings) == 0
    printed = capsys.readouterr().out
    assert "Ensayo, no se escribió: 2 partidos" in printed
    assert "Club 1 - Club 2" in printed and "Player Number101" in printed
    assert "already_started" in printed
    assert stored(seeded) == []
    assert cli.main(["upcoming", "--write"], settings=settings) == 0
    assert "Guardados: 2 partidos." in capsys.readouterr().out
    assert len(stored(seeded)) == 2
