"""Stored API-Football season answers to normalised fixtures."""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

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
_MAX_ID = 2**63 - 1
# Names are indexed; an oversized one would abort the whole payload.
_MAX_TEXT = 200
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


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _bounded(value: str, path: str) -> str:
    if len(value) > _MAX_TEXT:
        raise InvalidFixture("DQ03", f"{path} is too long")
    return value


def _get(source: Mapping[str, Any], path: str) -> Any:
    """A required, non-null value at a dotted path."""
    value: Any = source
    for key in path.split("."):
        if not isinstance(value, dict):
            raise InvalidFixture("DQ03", f"{path} is not inside an object")
        value = value.get(key)
        if value is None:
            raise InvalidFixture("DQ01", f"{path} is missing")
    return value


def _id(row: Mapping[str, Any], path: str) -> int:
    value = _get(row, path)
    if not _is_int(value) or not 0 < value <= _MAX_ID:
        raise InvalidFixture("DQ03", f"{path} is not a positive integer")
    return value


def _string(row: Mapping[str, Any], path: str) -> str:
    value = _get(row, path)
    if not isinstance(value, str):
        raise InvalidFixture("DQ03", f"{path} is not text")
    if not value.strip():
        raise InvalidFixture("DQ01", f"{path} is empty")
    return _bounded(value.strip(), path)


def _optional_string(source: Mapping[str, Any], key: str, path: str) -> str | None:
    value = source.get(key)
    if value is not None and not isinstance(value, str):
        raise InvalidFixture("DQ03", f"{path} is not text")
    return _bounded((value or "").strip(), path) or None


def _kickoff(row: Mapping[str, Any]) -> datetime:
    value = _string(row, "fixture.date")
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is not None:
            return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    raise InvalidFixture("DQ03", "fixture.date is not a time with offset")


def _score(row: Mapping[str, Any], name: str, *, required: bool = False) -> Score:
    path = f"score.{name}"
    pair = _get(row, path) if required else _get(row, "score").get(name)
    if pair is None:
        return Score()
    if not isinstance(pair, dict):
        raise InvalidFixture("DQ03", f"{path} is not an object")
    values = [pair.get("home"), pair.get("away")]
    for goals in values:
        if goals is not None and (not _is_int(goals) or goals > _MAX_GOALS):
            raise InvalidFixture("DQ03", f"{path} is not a number of goals")
    return Score(*values)


def _venue(row: Mapping[str, Any]) -> Venue | None:
    venue = _get(row, "fixture").get("venue")
    if venue is None:
        return None
    if not isinstance(venue, dict):
        raise InvalidFixture("DQ03", "fixture.venue is not an object")
    name = _optional_string(venue, "name", "fixture.venue.name")
    city = _optional_string(venue, "city", "fixture.venue.city")
    # Without an id there is nothing to map a venue entity to.
    if venue.get("id") is None or name is None:
        return None
    return Venue(str(_id(row, "fixture.venue.id")), name, city)


def _team(row: Mapping[str, Any], side: str) -> Team:
    return Team(str(_id(row, f"teams.{side}.id")), _string(row, f"teams.{side}.name"))


def parse_row(row: object, params: Mapping[str, int]) -> NormalisedFixture:
    """One provider row, or InvalidFixture."""
    if not isinstance(row, dict):
        raise InvalidFixture("DQ03", "row is not an object")
    league_id, season = _id(row, "league.id"), _id(row, "league.season")
    if (league_id, season) != (params["league"], params["season"]):
        raise InvalidFixture("DQ01", "league or season differs from the request")
    round_name = _string(row, "league.round")
    return NormalisedFixture(
        external_id=str(_id(row, "fixture.id")),
        league=League(
            str(league_id),
            _string(row, "league.name"),
            _optional_string(row["league"], "country", "league.country"),
        ),
        season_label=str(season),
        home=_team(row, "home"),
        away=_team(row, "away"),
        kickoff_at=_kickoff(row),
        status=_string(row, "fixture.status.short"),
        round=round_name,
        stage=stage_from_round(round_name),
        venue=_venue(row),
        regulation=_score(row, "fulltime", required=True),
        extra_time=_score(row, "extratime"),
        penalties=_score(row, "penalty"),
    )


class ApiFootballFixtureParser:
    """FixtureParserPort. Change the version whenever the output can change."""

    version = "api_football-fixtures-1"
    rules: tuple[tuple[str, str], ...] = (
        ("DQ01", "critical"),
        ("DQ02", "critical"),
        ("DQ03", "critical"),
        ("DQ04", "warning"),  # no venue
        ("DQ_STAGE", "warning"),  # unknown round name
    )

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> FixtureBatch:
        if not (
            isinstance(response, list)
            and response
            and len(response) == results
            and _is_int(params.get("league"))
            and _is_int(params.get("season"))
        ):
            rejected = RejectedRow(None, "DQ03", "invalid payload envelope")
            return FixtureBatch((), (rejected,), (), 0, {})
        fixtures: list[NormalisedFixture] = []
        rejected_rows: list[RejectedRow] = []
        warnings: list[RowWarning] = []
        seen: dict[str, int] = {}
        for index, row in enumerate(response):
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
        return FixtureBatch(
            tuple(fixtures),
            tuple(rejected_rows),
            tuple(warnings),
            len(response),
            seen,
        )
