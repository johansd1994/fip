"""The card queries and command on a test database. All data is synthetic."""

from datetime import UTC, datetime, timedelta

import pytest

from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.api_football_details import DETAIL_PARSERS
from src.config.settings import Settings
from src.pipelines.cards import cli
from src.pipelines.cards.data import load_matches
from tests.detail_rows import lineup, player_stats, team_players
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: clean test database)
    publish,
    save,
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration


def seed(engine, season, weeks=3):  # noqa: F811
    rows = []
    for week in range(weeks):
        when = datetime(season, 9, 3, 15, tzinfo=UTC) + timedelta(weeks=week)
        number = season * 100 + week
        rows.append(fixture_row(number, kickoff=when.isoformat()))
    calendar(engine, *rows, season=season)
    for week in range(weeks):
        number = season * 100 + week
        params = {"fixture": number}
        save(
            engine,
            "fixtures/lineups",
            params,
            [lineup(t, starters=(t * 10,), substitutes=(t * 10 + 1,)) for t in (1, 2)],
        )
        cards = {"cards": {"yellow": 1, "red": 0}}
        save(
            engine,
            "fixtures/players",
            params,
            [team_players(t, player_stats(t * 10, **cards)) for t in (1, 2)],
        )
    publish(engine, PostgresSnapshotStore, DETAIL_PARSERS)


def test_only_2022_and_2023_are_read(engine):  # noqa: F811
    for season in (2022, 2023, 2024):
        seed(engine, season)
    matches = load_matches(engine)
    assert sorted({m.season for m in matches}) == ["2022", "2023"]
    assert len(matches) == 6
    first = matches[0]
    assert first.counts and first.known_at == first.kickoff + timedelta(hours=24)
    starter = next(p for p in first.players if p.starter)
    assert (starter.yellow, starter.minutes, starter.red) == (True, 90.0, False)
    bench = next(p for p in first.players if not p.starter)
    assert bench.yellow is None and bench.minutes is None


def test_the_command_writes_the_same_files_twice(engine, tmp_path):  # noqa: F811
    for season in (2022, 2023):
        seed(engine, season, weeks=60)
    settings = Settings(database_url=engine.url.render_as_string(hide_password=False))
    written = []
    for folder in ("a", "b"):
        arguments = ["evaluate", "--out", str(tmp_path / folder)]
        assert cli.main(arguments, settings=settings) == 0
        written.append(
            [
                (tmp_path / folder / name).read_bytes()
                for name in ("evaluation.json", "summary.md")
            ]
        )
    assert written[0] == written[1]


def test_the_command_needs_both_seasons(engine, tmp_path, capsys):  # noqa: F811
    seed(engine, 2022)
    settings = Settings(database_url=engine.url.render_as_string(hide_password=False))
    assert cli.main(["evaluate", "--out", str(tmp_path)], settings=settings) == 1
    assert "Faltan partidos" in capsys.readouterr().err
