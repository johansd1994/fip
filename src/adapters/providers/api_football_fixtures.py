"""Stored API-Football season answers to normalised fixtures."""

import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from src.adapters.providers.api_football import (
    DATE_ENDPOINT,
    FIXTURES_ENDPOINT,
    LEAGUE_IDS,
)
from src.adapters.providers.api_football_fields import (
    get,
    is_int,
    optional_string,
    positive_id,
    string,
)
from src.application.ports import FixtureBatch, RejectedRow, RowWarning
from src.domain.fixtures import (
    InvalidFixture,
    League,
    NormalisedFixture,
    Score,
    Stage,
    Team,
    Venue,
)

# Far above any real score; keeps values inside the database integer range.
_MAX_GOALS = 1000
_SUFFIX = re.compile(r" - [0-9]+$")
_STAGES = (
    (re.compile(r"Regular Season"), Stage.REGULAR_SEASON),
    (re.compile(r"Relegation (Round|Decider)"), Stage.RELEGATION),
    # In both cups "Play-offs" is the last qualifying round.
    (
        re.compile(r"Preliminary Round|(1st|2nd|3rd) Qualifying Round|Play-offs"),
        Stage.QUALIFYING,
    ),
    (re.compile(r"Group [A-H]|Group Stage"), Stage.GROUP),
    (re.compile(r"League Stage"), Stage.LEAGUE_PHASE),
    (
        re.compile(
            r"Knockout Round Play-offs|Round of 16|Quarter-finals|Semi-finals|Final"
        ),
        Stage.KNOCKOUT,
    ),
)


def stage_from_round(name: str) -> Stage:
    base = _SUFFIX.sub("", name)
    return next(
        (stage for pattern, stage in _STAGES if pattern.fullmatch(base)),
        Stage.UNKNOWN,
    )


def _kickoff(row: Mapping[str, Any]) -> datetime:
    value = string(row, "fixture.date")
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is not None:
            return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    raise InvalidFixture("DQ03", "fixture.date is not a time with offset")


def _score(row: Mapping[str, Any], name: str, *, required: bool = False) -> Score:
    path = f"score.{name}"
    pair = get(row, path) if required else get(row, "score").get(name)
    if pair is None:
        return Score()
    if not isinstance(pair, dict):
        raise InvalidFixture("DQ03", f"{path} is not an object")
    values = [pair.get("home"), pair.get("away")]
    for goals in values:
        if goals is not None and (not is_int(goals) or goals > _MAX_GOALS):
            raise InvalidFixture("DQ03", f"{path} is not a number of goals")
    return Score(*values)


def _venue(row: Mapping[str, Any]) -> Venue | None:
    venue = get(row, "fixture").get("venue")
    if venue is None:
        return None
    if not isinstance(venue, dict):
        raise InvalidFixture("DQ03", "fixture.venue is not an object")
    name = optional_string(venue, "name", "fixture.venue.name")
    city = optional_string(venue, "city", "fixture.venue.city")
    # Without an id there is nothing to map a venue entity to.
    if venue.get("id") is None or name is None:
        return None
    return Venue(str(positive_id(row, "fixture.venue.id")), name, city)


def _team(row: Mapping[str, Any], side: str) -> Team:
    return Team(
        str(positive_id(row, f"teams.{side}.id")), string(row, f"teams.{side}.name")
    )


def parse_row(
    row: object, params: Mapping[str, int] | None = None
) -> NormalisedFixture:
    """One provider row, or InvalidFixture.

    params, when given, is the league and season the row must belong to.
    """
    if not isinstance(row, dict):
        raise InvalidFixture("DQ03", "row is not an object")
    league_id, season = positive_id(row, "league.id"), positive_id(row, "league.season")
    if params and (league_id, season) != (params["league"], params["season"]):
        raise InvalidFixture("DQ01", "league or season differs from the request")
    round_name = string(row, "league.round")
    return NormalisedFixture(
        external_id=str(positive_id(row, "fixture.id")),
        league=League(
            str(league_id),
            string(row, "league.name"),
            optional_string(row["league"], "country", "league.country"),
        ),
        season_label=str(season),
        home=_team(row, "home"),
        away=_team(row, "away"),
        kickoff_at=_kickoff(row),
        status=string(row, "fixture.status.short"),
        round=round_name,
        stage=stage_from_round(round_name),
        venue=_venue(row),
        regulation=_score(row, "fulltime", required=True),
        extra_time=_score(row, "extratime"),
        penalties=_score(row, "penalty"),
    )


class ApiFootballFixtureParser:
    """FixtureParserPort. Change the version whenever the output can change."""

    endpoint = FIXTURES_ENDPOINT
    version = "api_football-fixtures-1"
    rules: tuple[tuple[str, str], ...] = (
        ("DQ01", "critical"),
        ("DQ02", "critical"),
        ("DQ03", "critical"),
        ("DQ04", "warning"),  # no venue
        ("DQ_STAGE", "warning"),  # unknown round name
        ("DQ_PENALTIES", "warning"),  # decided on penalties, no score
    )

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> FixtureBatch:
        if not (
            isinstance(response, list)
            and response
            and len(response) == results
            and is_int(params.get("league"))
            and is_int(params.get("season"))
        ):
            rejected = RejectedRow(None, "DQ03", "invalid payload envelope")
            return FixtureBatch((), (rejected,), (), 1, {})
        return _batch(enumerate(response), params)


def _batch(
    rows: Iterable[tuple[int, object]], params: Mapping[str, int] | None
) -> FixtureBatch:
    fixtures: list[NormalisedFixture] = []
    rejected_rows: list[RejectedRow] = []
    warnings: list[RowWarning] = []
    seen: dict[str, int] = {}
    count = 0
    for index, row in rows:
        count += 1
        try:
            fixture = parse_row(row, params)
            if fixture.external_id in seen:
                raise InvalidFixture("DQ01", "repeated fixture id")
        except InvalidFixture as error:
            rejected_rows.append(RejectedRow(index, error.rule_id, error.reason))
            continue
        seen[fixture.external_id] = index
        fixtures.append(fixture)
        if fixture.venue is None:
            warnings.append(RowWarning(index, "DQ04"))
        if fixture.stage is Stage.UNKNOWN:
            warnings.append(RowWarning(index, "DQ_STAGE"))
        if fixture.status == "PEN" and fixture.penalties.home is None:
            warnings.append(RowWarning(index, "DQ_PENALTIES"))
    return FixtureBatch(
        tuple(fixtures),
        tuple(rejected_rows),
        tuple(warnings),
        count,
        seen,
    )


def other_league(row: object) -> bool:
    """Clearly a competition outside the allowed ones. Unreadable rows are not."""
    league = row.get("league") if isinstance(row, dict) else None
    number = league.get("id") if isinstance(league, dict) else None
    return is_int(number) and number not in LEAGUE_IDS.values()


class ApiFootballDateFixtureParser:
    """FixtureParserPort over the matches of one day, of every competition.

    Each row says its own season; only the allowed leagues are read.
    """

    endpoint = DATE_ENDPOINT
    version = "api_football-date-1"
    rules = ApiFootballFixtureParser.rules

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> FixtureBatch:
        if not (
            isinstance(response, list)
            and len(response) == results
            and isinstance(params.get("date"), str)
        ):
            rejected = RejectedRow(None, "DQ03", "invalid payload envelope")
            return FixtureBatch((), (rejected,), (), 1, {})
        allowed = (
            (index, row) for index, row in enumerate(response) if not other_league(row)
        )
        return _batch(allowed, None)
