"""Reads of ml.upcoming_cards for the API."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, RowMapping, text

from src.adapters.db.card_queries import sheets_of
from src.adapters.db.query_scope import read_scope
from src.application.queries.cards import (
    CardMeasured,
    CardPerformanceSource,
    CardTeamMatch,
    StarterOutcome,
    StoredCards,
    StoredCardSide,
)
from src.application.queries.fixtures import Ref
from src.domain.cards import FORECAST_VERSION, Appearance, booked
from src.domain.fixtures import FINISHED_STATUSES

# A row for another kickoff never counts: a rescheduled match shows nothing.
_LATEST = """
SELECT DISTINCT ON (p.fixture_id) p.*, f.home_team_id, f.away_team_id
FROM ml.upcoming_cards p
JOIN silver.fixtures f ON f.fixture_id = p.fixture_id
JOIN silver.current_fixture_revisions r
    ON r.fixture_id = p.fixture_id AND r.kickoff_at = p.kickoff_at
WHERE p.forecast_version = :version AND {where}
ORDER BY p.fixture_id, p.published_at DESC, p.card_id DESC
"""
_COUNTING = _LATEST.format(where="p.fixture_id = ANY(:fixtures)")
_FINISHED = _LATEST.format(where="r.status = ANY(:finished)")
_NAMES = "SELECT player_id, name FROM silver.players WHERE player_id = ANY(:players)"


def _side(row: RowMapping, side: str, names: dict[int, str]) -> StoredCardSide:
    return StoredCardSide(
        row[f"{side}_expected"],
        row[f"{side}_mean"],
        row[f"{side}_sheet_at"],
        tuple(
            (Ref(s["player_id"], names[s["player_id"]]), s["probability"])
            for s in row[f"{side}_starters"]
        ),
    )


def counting_cards(
    connection: Connection, fixtures: Sequence[int]
) -> dict[int, StoredCards]:
    """Only the fixtures with a forecast for their current kickoff."""
    params = {"version": FORECAST_VERSION, "fixtures": list(fixtures)}
    rows = connection.execute(text(_COUNTING), params).mappings().all()
    players = [
        s["player_id"]
        for row in rows
        for side in ("home", "away")
        for s in row[f"{side}_starters"]
    ]
    names = dict(connection.execute(text(_NAMES), {"players": players}).tuples().all())
    return {
        row["fixture_id"]: StoredCards(
            row["forecast_version"],
            row["computed_at"],
            row["published_at"],
            _side(row, "home", names),
            _side(row, "away", names),
            row["red_rate"],
            tuple(row["warnings"]),
        )
        for row in rows
    }


def _team_match(row: RowMapping, side: str, sheet: list[Any]) -> CardTeamMatch:
    players = {
        s["player_id"]: Appearance(
            s["player_id"],
            s["team_id"],
            s["is_starter"],
            s["position"],
            None if s["minutes"] is None else float(s["minutes"]),
            None if s["yellow"] is None else s["yellow"] > 0,
            bool(s["red"]),
        )
        for s in sheet
    }
    return CardTeamMatch(
        row[f"{side}_expected"],
        row[f"{side}_mean"],
        booked(tuple(players.values())),
        tuple(
            StarterOutcome(
                s["probability"], s["baseline"], players[s["player_id"]].yellow
            )
            for s in row[f"{side}_starters"]
            if s["player_id"] in players and players[s["player_id"]].starter
        ),
    )


def measured_cards(connection: Connection) -> CardPerformanceSource:
    params = {"version": FORECAST_VERSION, "finished": sorted(FINISHED_STATUSES)}
    rows = connection.execute(text(_FINISHED), params).mappings().all()
    ids = [row["fixture_id"] for row in rows]
    sheets: dict[tuple[int, int], list[Any]] = defaultdict(list)
    query = sheets_of("SELECT unnest(CAST(:ids AS bigint[]))")
    for sheet in connection.execute(text(query), {"ids": ids}).mappings():
        sheets[sheet["fixture_id"], sheet["team_id"]].append(sheet)
    matches = [
        CardMeasured(
            tuple(
                _team_match(
                    row, side, sheets[row["fixture_id"], row[f"{side}_team_id"]]
                )
                for side in ("home", "away")
            )
        )
        for row in rows
    ]
    scope = read_scope(connection, "f.fixture_id = ANY(:ids)", {"ids": ids})
    return CardPerformanceSource(matches, scope)
