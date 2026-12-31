"""Yellow cards per team and per starter (docs/ml/03-cards.md). Pure maths.

A History only learns the matches it is given: the caller adds a match once its
result is known at the cutoff of the forecast. The source does not count a second
yellow, so a team's total is its number of booked players.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import exp, lgamma, log

SEPARATION = timedelta(hours=36)  # two clubs closer than this: two people, one id
PRIOR_STARTS = 5.0  # shrinkage of a player's minutes per start; not tuned
_ORIGIN = datetime.fromisoformat("2022-01-01T00:00:00+00:00")

# The configuration chosen in 2022/23 by T1, frozen: nothing is tuned again.
FORECAST_VERSION = "c1"
TEAM_STRENGTH = 20.0  # matches
TEAM_HALF_LIFE = 180.0  # days
PLAYER_STRENGTH = 3600.0  # minutes
PLAYER_HALF_LIFE: float | None = None
BY_POSITION = True
LINEUP_WEIGHT = 0.5  # of the eleven, in each starter's probability
TOTAL_WEIGHT = 0.0  # of the eleven, in the team total


@dataclass(frozen=True)
class Appearance:
    player: int
    team: int
    starter: bool
    position: str | None
    minutes: float | None
    yellow: bool | None  # None is unknown, never "not booked"
    red: bool


@dataclass(frozen=True)
class CardMatch:
    fixture_id: int
    league: str
    season: str
    counts: bool  # regular season of a league; otherwise it only shows identities
    home: int
    away: int
    kickoff: datetime
    cutoff: datetime
    known_at: datetime | None
    players: tuple[Appearance, ...]

    def sheet(self, team: int) -> tuple[Appearance, ...]:
        return tuple(p for p in self.players if p.team == team)


def booked(players: Sequence[Appearance]) -> int | None:
    """Booked players of one sheet; None when anyone who played lacks the data."""
    known = [p for p in players if p.yellow is not None]
    if not known or any(p.yellow is None and p.minutes for p in players):
        return None
    return sum(bool(p.yellow) for p in known)


def position_group(code: str | None) -> str | None:
    """Keeper, defender, midfield or forward from the source's position code."""
    if not code:
        return None
    if code in ("G", "GK"):
        return "keeper"
    if code.startswith("CD") or code in ("LB", "RB", "D", "DC", "DL", "DR"):
        return "defender"
    if code.startswith(("F", "CF")) or code in ("LF", "RF", "RCF"):
        return "forward"
    return "midfield"


@dataclass(frozen=True)
class Tally:
    """Yellows of a team's matches and how many were at each venue, decayed."""

    yellows: float = 0.0
    at_home: float = 0.0
    away: float = 0.0

    def factor(self, mean_home: float, mean_away: float, strength: float) -> float:
        """Observed over expected, shrunk to 1 by `strength` matches."""
        prior = strength * (mean_home + mean_away) / 2
        expected = self.at_home * mean_home + self.away * mean_away
        return (self.yellows + prior) / (expected + prior)


@dataclass(frozen=True)
class Player:
    """What was known of one listed starter before a match."""

    player: int
    yellows: float
    minutes: float  # played, decayed like the yellows
    league_rate: float  # yellows per minute of the league's starters
    position_rate: float  # the same for the player's usual position
    expected_minutes: float
    league_minutes: float  # minutes of a league starter

    def rate_factor(self, strength: float, by_position: bool) -> float:
        """Yellows per minute over the league's starters, shrunk by `strength`."""
        prior = self.position_rate if by_position else self.league_rate
        rate = (self.yellows + strength * prior) / (self.minutes + strength)
        return rate / self.league_rate


@dataclass(frozen=True)
class Context:
    """Everything a forecast of one team in one match reads."""

    mean: float  # league mean of this venue
    mean_home: float
    mean_away: float
    attack: Tally  # the team's own yellows
    defence: Tally  # the yellows its rivals got against this opponent
    starter_share: float  # share of the league's starters of this venue booked
    red_share: float  # share of team-matches with a red card

    def factors(self, strength: float) -> tuple[float, float]:
        """The team's own tendency and the one its opponent provokes."""
        means = self.mean_home, self.mean_away
        return (
            self.attack.factor(*means, strength),
            self.defence.factor(*means, strength),
        )


def lineup_factor(
    players: Sequence[Player], strength: float, by_position: bool
) -> float | None:
    """Mean rate factor of an eleven, weighted by expected minutes."""
    minutes = sum(p.expected_minutes for p in players)
    if not minutes:
        return None
    return (
        sum(p.rate_factor(strength, by_position) * p.expected_minutes for p in players)
        / minutes
    )


def expected_yellows(
    context: Context, team_strength: float, lineup: float | None, weight: float
) -> float:
    """League and venue mean, times the rival, times the team's own tendency
    replaced by that of the eleven in proportion `weight`. A weight of 0, or no
    eleven, leaves the team forecast."""
    own, rival = context.factors(team_strength)
    if lineup is not None:
        own = own ** (1 - weight) * lineup**weight
    return context.mean * rival * own


def booking_probability(share: float, ratio: float) -> float:
    """The league share with its hazard multiplied by `ratio`."""
    return 1 - exp(log(1 - share) * ratio) if share < 1 else 1.0


def starter_probability(
    context: Context,
    team_strength: float,
    known: Player,
    strength: float,
    by_position: bool,
    weight: float,
) -> float:
    """Probability of a yellow of one starter, given he starts."""
    own, rival = context.factors(team_strength)
    ratio = (
        rival
        * own ** (1 - weight)
        * known.rate_factor(strength, by_position)
        * known.expected_minutes
        / known.league_minutes
    )
    return booking_probability(context.starter_share, ratio)


def poisson(count: int, mean: float) -> float:
    return exp(count * log(mean) - mean - lgamma(count + 1))


def at_least(count: int, mean: float) -> float:
    return 1 - sum(poisson(k, mean) for k in range(count))


class History:
    """What is known so far. `half_life` in days; None weighs every match alike.

    League means are never decayed: only teams and players are.
    """

    def __init__(self, half_life: float | None = None) -> None:
        self.half_life = half_life
        self.mixed: set[int] = set()  # ids seen in two clubs too close in time
        self._league: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0.0])
        self._attack: dict[tuple, list[float]] = defaultdict(lambda: [0.0] * 3)
        self._defence: dict[tuple, list[float]] = defaultdict(lambda: [0.0] * 3)
        self._player: dict[int, list[float]] = defaultdict(lambda: [0.0] * 4)
        self._positions: dict[int, dict[str, int]] = defaultdict(dict)
        self._seen: dict[int, list[tuple[datetime, int]]] = defaultdict(list)
        # Kickoff, match and starters of each team's latest league sheet.
        self._eleven: dict[int, tuple[datetime, int, tuple[int, ...]]] = {}

    def _weight(self, when: datetime) -> float:
        if self.half_life is None:
            return 1.0
        return 2.0 ** ((when - _ORIGIN) / timedelta(days=self.half_life))

    def _sum(self, key: tuple, value: float, count: float = 1.0) -> None:
        total = self._league[key]
        total[0] += value
        total[1] += count

    def _ratio(self, key: tuple) -> float | None:
        value, count = self._league.get(key, (0.0, 0.0))
        return value / count if count else None

    def add(self, match: CardMatch) -> None:
        for p in match.players:
            seen = self._seen[p.player]
            if any(
                team != p.team and abs(match.kickoff - when) < SEPARATION
                for when, team in seen
            ):
                self.mixed.add(p.player)
            seen.append((match.kickoff, p.team))
        if match.counts:
            self._add_sheet(match, match.home, match.away)
            self._add_sheet(match, match.away, match.home)

    def _add_sheet(self, match: CardMatch, team: int, rival: int) -> None:
        sheet = match.sheet(team)
        eleven = tuple(p.player for p in sheet if p.starter)
        last = self._eleven.get(team)
        if eleven and (last is None or last[0] < match.kickoff):
            self._eleven[team] = match.kickoff, match.fixture_id, eleven
        total = booked(sheet)
        if total is None:
            return
        league, at_home = match.league, team == match.home
        weight = self._weight(match.kickoff)
        self._sum((league, "venue", at_home), total)
        self._sum((league, "red"), any(p.red for p in sheet))
        for table, key in ((self._attack, team), (self._defence, rival)):
            tally = table[league, key]
            tally[0] += weight * total
            tally[1 if at_home else 2] += weight
        for p in sheet:
            if p.yellow is None or not p.minutes:
                continue
            group = position_group(p.position)
            own = self._player[p.player]
            own[0] += weight * p.yellow
            own[1] += weight * p.minutes
            if group:
                counts = self._positions[p.player]
                counts[group] = counts.get(group, 0) + 1
            if p.starter:
                own[2] += p.minutes
                own[3] += 1
                self._sum((league, "share", at_home), p.yellow)
                self._sum((league, "rate"), p.yellow, p.minutes)
                if group:
                    self._sum((league, "rate", group), p.yellow, p.minutes)
                self._sum((league, "minutes"), p.minutes)

    def known_rows(self, league: str) -> int:
        """Team-matches of the league with card data."""
        return int(
            sum(self._league.get((league, "venue", v), (0, 0))[1] for v in (0, 1))
        )

    def context(self, match: CardMatch, team: int) -> Context | None:
        """None while the league lacks data of one of the venues."""
        league, at_home = match.league, team == match.home
        rival = match.away if at_home else match.home
        home = self._ratio((league, "venue", True))
        away = self._ratio((league, "venue", False))
        share = self._ratio((league, "share", at_home))
        if not home or not away or not share:
            return None
        now = self._weight(match.cutoff)
        attack, defence = (
            Tally(*(v / now for v in table.get((league, key), (0.0, 0.0, 0.0))))
            for table, key in ((self._attack, team), (self._defence, rival))
        )
        return Context(
            mean=home if at_home else away,
            mean_home=home,
            mean_away=away,
            attack=attack,
            defence=defence,
            starter_share=share,
            red_share=self._ratio((league, "red")) or 0.0,
        )

    def player(self, match: CardMatch, player: int) -> Player:
        """A new player has no minutes, so the priors: needs a context first."""
        league = match.league
        rate = self._ratio((league, "rate"))
        minutes = self._ratio((league, "minutes"))
        if rate is None or minutes is None:
            raise ValueError("a league without starters has no player forecast")
        positions = self._positions.get(player)
        usual = max(sorted(positions), key=positions.__getitem__) if positions else None
        yellows, played, started, starts = self._player.get(player, (0.0,) * 4)
        now = self._weight(match.cutoff)
        return Player(
            player=player,
            yellows=yellows / now,
            minutes=played / now,
            league_rate=rate,
            position_rate=self._ratio((league, "rate", usual)) or rate,
            expected_minutes=(started + PRIOR_STARTS * minutes)
            / (starts + PRIOR_STARTS),
            league_minutes=minutes,
        )

    def previous_sheet(self, team: int) -> tuple[datetime, int, tuple] | None:
        """Kickoff, match and starters of the team's latest known league sheet."""
        return self._eleven.get(team)

    def previous_eleven(self, team: int) -> tuple[int, ...] | None:
        found = self.previous_sheet(team)
        return None if found is None else found[2]
