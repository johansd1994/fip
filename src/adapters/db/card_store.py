"""What a card forecast reads, and ml.upcoming_cards: insert only."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC

from sqlalchemy import Engine, text

from src.adapters.db.card_queries import read_card_rows
from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import silver_locked
from src.adapters.db.upcoming_store import (
    insert_before_kickoff,
    read_candidates,
    refusal,
)
from src.analytics.cohort import COHORT
from src.application.ports import CardForecast, CardInputs, CardSide
from src.domain.upcoming import FIRST_SEASON, HORIZON, season_of

_NAMES = "SELECT player_id, name FROM silver.players WHERE player_id = ANY(:players)"
_SIDE = ("expected", "mean", "sheet_fixture_id", "sheet_at", "starters")
_COLUMNS = (
    "fixture_id",
    "forecast_version",
    "computed_at",
    "kickoff_at",
    *(f"{side}_{name}" for side in ("home", "away") for name in _SIDE),
    "red_rate",
    "trained_matches",
    "trained_through",
    "inputs_sha256",
    "code_revision",
    "warnings",
)
_INSERT = (
    f"INSERT INTO ml.upcoming_cards ({', '.join(_COLUMNS)}) VALUES ("
    + ", ".join(
        f"CAST(:{c} AS jsonb)" if c.endswith("_starters") else f":{c}" for c in _COLUMNS
    )
    + ")"
)
_LATE = "upcoming_cards_published_before_kickoff"


class PostgresCardSource:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def read(self) -> CardInputs:
        with read_only(self._engine) as connection:
            # First, so nothing read can be newer than the instant claims.
            instant = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
            instant = instant.astimezone(UTC)
            # The week ahead may belong to the season that starts on 1 July.
            last = season_of(instant + HORIZON)
            revisions, current, sheets = read_card_rows(
                connection,
                COHORT.provider,
                [str(year) for year in range(FIRST_SEASON, last + 1)],
            )
            players = sorted({r["player_id"] for r in sheets})
            names = connection.execute(text(_NAMES), {"players": players})
            return CardInputs(
                instant=instant,
                revisions=revisions,
                current=current,
                sheets=sheets,
                candidates=read_candidates(connection, instant),
                names=dict(names.tuples().all()),
            )


def _side(prefix: str, side: CardSide) -> dict:
    values = (
        side.expected_yellows,
        side.league_mean,
        side.sheet_fixture_id,
        side.sheet_kickoff_at,
        json.dumps([asdict(s) for s in side.starters], allow_nan=False),
    )
    return {f"{prefix}_{name}": v for name, v in zip(_SIDE, values, strict=True)}


def _record(row: CardForecast) -> dict:
    return {
        "fixture_id": row.fixture_id,
        "forecast_version": row.version,
        "computed_at": row.computed_at,
        "kickoff_at": row.kickoff_at,
        **_side("home", row.home),
        **_side("away", row.away),
        "red_rate": row.league_red_rate,
        "trained_matches": row.trained_team_matches,
        "trained_through": row.trained_through,
        "inputs_sha256": row.inputs_sha256,
        "code_revision": row.code_revision,
        "warnings": list(row.warnings),
    }


class PostgresCardStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def append(self, rows: Sequence[CardForecast]) -> dict[int, str]:
        refused = {}
        # The silver lock: no import can move a match between check and insert.
        with silver_locked(self._engine) as connection:
            for row in sorted(rows, key=lambda r: r.fixture_id):
                reason = refusal(connection, row) or insert_before_kickoff(
                    connection, _INSERT, [_record(row)], _LATE
                )
                if reason:
                    refused[row.fixture_id] = reason
        return refused
