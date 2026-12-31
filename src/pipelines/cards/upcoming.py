"""Forecast the cards of the matches of the next days with the frozen c1.

Every league sheet known at the calculation instant, 2025/26 included, is used to
fit. Nothing is tuned or scored here, and the evaluation keeps its season guard.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from src.application.ports import (
    CardForecast,
    CardInputs,
    CardSide,
    CardSourcePort,
    CardStarter,
    CardStorePort,
    UpcomingCandidate,
)
from src.domain import cards
from src.domain.cards import CardMatch, Context, History, booked
from src.domain.upcoming import FIRST_SEASON, HORIZON, MIN_TEAM_MATCHES, season_of
from src.pipelines.cards.data import assemble
from src.pipelines.cards.evaluate import data_sha256
from src.pipelines.models.upcoming import Skipped, skipped_match, sorted_out

_ELEVEN = 11
_LIGUE_1 = "61"  # the provider's id: its team gain was not conclusive in T1


@dataclass(frozen=True)
class Computed:
    rows: tuple[CardForecast, ...]
    skipped: tuple[Skipped, ...]
    matches: Mapping[int, UpcomingCandidate]  # the forecast ones
    names: Mapping[int, str]


class _Known:
    """The history known at the instant and what the warnings read of it."""

    def __init__(self, matches: Sequence[CardMatch]) -> None:
        self.teams = History(cards.TEAM_HALF_LIFE)
        self.players = History(cards.PLAYER_HALF_LIFE)
        self.team_matches: Counter[int] = Counter()  # with card data
        self.latest: dict[int, datetime] = {}  # finished league match of a team
        self.through: dict[str, datetime] = {}  # by league, with card data
        for match in sorted(matches, key=lambda m: (m.kickoff, m.fixture_id)):
            self.teams.add(match)
            self.players.add(match)
            if not match.counts:
                continue
            for team in (match.home, match.away):
                self.latest[team] = match.kickoff
                if booked(match.sheet(team)) is not None:
                    self.team_matches[team] += 1
                    self.through[match.league] = match.kickoff

    def eleven(self, team: int) -> tuple[datetime | None, int | None, list[int]]:
        """The probable starters: the latest sheet, mixed identities left out."""
        sheet = self.players.previous_sheet(team)
        if sheet is None:
            return None, None, []
        kickoff, fixture_id, listed = sheet
        if len(listed) > _ELEVEN:  # a contradictory sheet names nobody
            return None, None, []
        return kickoff, fixture_id, [p for p in listed if p not in self.players.mixed]

    def side(
        self, match: CardMatch, team: int, context: Context, listed: Sequence[int]
    ) -> CardSide:
        starters = [
            CardStarter(
                player,
                cards.starter_probability(
                    context,
                    cards.TEAM_STRENGTH,
                    self.players.player(match, player),
                    cards.PLAYER_STRENGTH,
                    cards.BY_POSITION,
                    cards.LINEUP_WEIGHT,
                ),
                context.starter_share,
            )
            for player in listed
        ]
        starters.sort(key=lambda s: (-s.probability, s.player_id))
        kickoff, fixture_id, _ = self.eleven(team)
        return CardSide(
            cards.expected_yellows(
                context, cards.TEAM_STRENGTH, None, cards.TOTAL_WEIGHT
            ),
            context.mean,
            fixture_id,
            kickoff,
            tuple(starters),
        )

    def warnings(self, teams: Sequence[int], league: str) -> tuple[str, ...]:
        sheets = [(team, self.eleven(team)[0]) for team in teams]
        found = {
            "stale_sheets": any(
                when is not None and when < self.latest[team] for team, when in sheets
            ),
            "no_sheet": any(when is None for _, when in sheets),
            "low_history": any(self.team_matches[t] < MIN_TEAM_MATCHES for t in teams),
            "ligue1_inconclusive": league == _LIGUE_1,
        }
        return tuple(name for name, on in found.items() if on)


def history_of(inputs: CardInputs) -> list[CardMatch]:
    """Every match of the served seasons, with only what was known then."""
    last = season_of(inputs.instant + HORIZON)
    return assemble(
        [r for r in inputs.revisions if r["available_at"] <= inputs.instant],
        inputs.current,
        [r for r in inputs.sheets if r["available_at"] <= inputs.instant],
        seasons={str(year) for year in range(FIRST_SEASON, last + 1)},
    )


def _probable(known: _Known, match: CardMatch) -> dict[int, list[int]]:
    """A player of both elevens has moved: he stays with the newer sheet."""
    teams = (match.home, match.away)
    sheets = {team: known.eleven(team) for team in teams}
    listed = {team: sheets[team][2] for team in teams}
    both = set(listed[match.home]) & set(listed[match.away])
    if both:
        older = min(teams, key=lambda t: (sheets[t][0], t))
        listed[older] = [p for p in listed[older] if p not in both]
    return listed


def compute(inputs: CardInputs, *, code_revision: str | None) -> Computed:
    matches, skipped = sorted_out(inputs.candidates, inputs.instant)
    rows: list[CardForecast] = []
    if matches:
        assembled = history_of(inputs)
        targets = {m.fixture_id: m for m in assembled}
        used = [
            m
            for m in assembled
            if m.known_at is not None and m.known_at <= inputs.instant
        ]
        known, digest = _Known(used), data_sha256(used)
        for fixture_id, candidate in matches.items():
            match = targets.get(fixture_id)
            contexts = []
            if match is not None:
                contexts = [
                    known.teams.context(match, team)
                    for team in (match.home, match.away)
                ]
            home, away = contexts or (None, None)
            if match is None or home is None or away is None:
                reason = "not_in_fit_data" if match is None else "no_card_data"
                skipped.append(skipped_match(candidate, reason))
                continue
            listed = _probable(known, match)
            rows.append(
                CardForecast(
                    fixture_id=fixture_id,
                    version=cards.FORECAST_VERSION,
                    computed_at=inputs.instant,
                    kickoff_at=match.kickoff,
                    home=known.side(match, match.home, home, listed[match.home]),
                    away=known.side(match, match.away, away, listed[match.away]),
                    league_red_rate=home.red_share,
                    trained_team_matches=known.teams.known_rows(match.league),
                    trained_through=known.through.get(match.league),
                    inputs_sha256=digest,
                    code_revision=code_revision,
                    warnings=known.warnings((match.home, match.away), candidate.league),
                )
            )
    forecast = {r.fixture_id: matches[r.fixture_id] for r in rows}
    return Computed(tuple(rows), tuple(skipped), forecast, inputs.names)


def run(
    source: CardSourcePort,
    store: CardStorePort,
    *,
    write: bool,
    code_revision: str | None,
) -> tuple[Computed, dict[int, str]]:
    """Compute and, only with write, store. Returns what the store refused."""
    found = compute(source.read(), code_revision=code_revision)
    refused = store.append(found.rows) if write and found.rows else {}
    return found, refused
