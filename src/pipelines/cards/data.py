"""Stored rows as CardMatch, with the historical availability of ADR 011."""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.card_queries import SEASONS, read_card_rows
from src.adapters.db.eda_queries import read_only
from src.analytics.cohort import COHORT
from src.domain.cards import Appearance, CardMatch
from src.domain.features import (
    CUTOFF_BEFORE_KICKOFF,
    ResultRevision,
    result_known_at,
)


class SeasonNotAllowed(Exception):
    """A row of a season the card forecast must not read."""


def assemble(
    revisions: Sequence[Mapping[str, Any]],
    current: Sequence[Mapping[str, Any]],
    sheets: Sequence[Mapping[str, Any]],
    seasons: Collection[str] = SEASONS,
) -> list[CardMatch]:
    """A match's cards are known when its result is (ADR 011).

    Only serving passes other seasons: the evaluation keeps the guard.
    """
    for row in (*revisions, *current):
        if row["season"] not in seasons:
            raise SeasonNotAllowed(row["season"])
    known_at = result_known_at(
        [
            ResultRevision(
                fixture_id=r["fixture_id"],
                league=r["league"],
                season=r["season"],
                home=r["home_team_id"],
                away=r["away_team_id"],
                kickoff=r["kickoff_at"],
                status=r["status"],
                goals_home=r["ft_home"],
                goals_away=r["ft_away"],
                available_at=r["available_at"],
                sequence=(str(r["payload_id"]), r["revision_no"]),
                counts_for_form=False,
            )
            for r in revisions
        ]
    )
    players: dict[int, list[Appearance]] = defaultdict(list)
    for r in sheets:
        players[r["fixture_id"]].append(
            Appearance(
                player=r["player_id"],
                team=r["team_id"],
                starter=r["is_starter"],
                position=r["position"],
                minutes=None if r["minutes"] is None else float(r["minutes"]),
                yellow=None if r["yellow"] is None else r["yellow"] > 0,
                red=bool(r["red"]),
            )
        )
    leagues = {c.external_id for c in COHORT.competitions if not c.cup}
    return [
        CardMatch(
            fixture_id=r["fixture_id"],
            league=r["league"],
            season=r["season"],
            counts=r["competition"] in leagues and r["stage"] == "regular_season",
            home=r["home_team_id"],
            away=r["away_team_id"],
            kickoff=r["kickoff_at"],
            cutoff=r["kickoff_at"] - CUTOFF_BEFORE_KICKOFF,
            known_at=known_at.get(r["fixture_id"]),
            players=tuple(players.get(r["fixture_id"], ())),
        )
        for r in current
    ]


def load_matches(engine: Engine) -> list[CardMatch]:
    with read_only(engine) as connection:
        return assemble(*read_card_rows(connection, COHORT.provider))
