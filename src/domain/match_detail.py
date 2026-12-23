"""Rows of injuries and match detail. None means unknown, never zero."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class SnapshotKind(StrEnum):
    INJURIES = "injuries"
    EVENTS = "events"
    STATISTICS = "statistics"
    LINEUPS = "lineups"
    PLAYERS = "players"


class RelatedRole(StrEnum):
    ASSIST = "assist"
    PLAYER_IN = "player_in"


@dataclass(frozen=True)
class PlayerRef:
    external_id: str
    name: str


@dataclass(frozen=True)
class MatchRow:
    row_no: int  # position in the source payload, after flattening
    team_external_id: str


@dataclass(frozen=True)
class InjuryRow(MatchRow):
    fixture_external_id: str
    player: PlayerRef
    report_kind: str
    reason: str


@dataclass(frozen=True)
class EventRow(MatchRow):
    player: PlayerRef | None
    related: PlayerRef | None
    related_role: RelatedRole | None
    event_type: str
    detail: str
    comments: str | None
    elapsed: int
    extra: int | None


@dataclass(frozen=True)
class LineupRow(MatchRow):
    player: PlayerRef
    is_starter: bool
    position: str | None
    shirt_number: int | None
    grid: str | None
    formation: str | None


@dataclass(frozen=True)
class TeamStatRow(MatchRow):
    stat_code: str
    value: Decimal | None
    unit: str


@dataclass(frozen=True)
class PlayerStatRow(MatchRow):
    player: PlayerRef
    stat_code: str
    value: Decimal | None
    unit: str
