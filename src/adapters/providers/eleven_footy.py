"""11footy databases: read-only reader and parser of the stored rows."""

import sqlite3
from collections.abc import Collection, Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.adapters.providers.dataset_files import DatasetError
from src.application.ports import FixtureBatch, RejectedRow, RowWarning
from src.domain.fixtures import (
    InvalidFixture,
    League,
    NormalisedFixture,
    Score,
    Stage,
    Team,
)
from src.domain.player_links import SheetEntry
from src.domain.providers import ELEVEN_FOOTY, may_create

ENDPOINT = "matches"
FIRST_SEASON = 2022

# Columns kept from matches, by name.
_MATCH = (
    "match_id",
    "competition_code",
    "stage",
    "matchday",
    "kickoff_utc",
    "status",
    "home_team_id",
    "away_team_id",
    "home_goals",
    "away_goals",
    "home_goals_on_pitch",
    "away_goals_on_pitch",
    "home_goals_regular_time",
    "away_goals_regular_time",
    "extra_time_played",
    "shootout_home_goals",
    "shootout_away_goals",
)
_COLUMNS = {
    "matches": (*_MATCH, "season_id"),
    "seasons": ("season_id", "season"),
    "teams": ("team_id", "name"),
    "competitions": ("code", "name", "country"),
}
_QUERY = (
    f"SELECT {', '.join(f'm.{c}' for c in _MATCH)}, c.name AS competition_name, "
    "c.country, s.season, h.name AS home_name, a.name AS away_name "
    "FROM matches m JOIN seasons s USING (season_id) "
    "JOIN competitions c ON c.code = m.competition_code "
    "JOIN teams h ON h.team_id = m.home_team_id "
    "JOIN teams a ON a.team_id = m.away_team_id "
    "WHERE s.season >= ? ORDER BY m.match_id"
)
# What _QUERY should return: a season that does not resolve counts too.
_SOURCE_COUNT = (
    "SELECT count(*) FROM matches m LEFT JOIN seasons s USING (season_id) "
    "WHERE s.season >= ? OR s.season IS NULL"
)


@contextmanager
def _database(
    path: Path, tables: Mapping[str, tuple[str, ...]]
) -> Iterator[sqlite3.Connection]:
    """A read-only connection to a file that has these columns."""
    # immutable: the verified file is never locked or journalled.
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as database:
            database.row_factory = sqlite3.Row
            for table, wanted in tables.items():
                found = database.execute(
                    f"SELECT name FROM pragma_table_info('{table}')"
                )
                missing = set(wanted) - {row["name"] for row in found}
                if missing:
                    names = ", ".join(sorted(missing))
                    raise DatasetError(
                        f"{path.name}: faltan columnas en {table}: {names}"
                    )
            yield database
    except sqlite3.Error:
        raise DatasetError(f"{path.name} no se puede leer") from None


def read_matches(path: Path) -> dict[tuple[str, int], list[dict[str, Any]]]:
    """Rows by (competition code, season), with only the fields in use."""
    with _database(path, _COLUMNS) as database:
        grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for row in database.execute(_QUERY, (FIRST_SEASON,)):
            key = row["competition_code"], row["season"]
            grouped.setdefault(key, []).append(dict(row))
        [expected] = database.execute(_SOURCE_COUNT, (FIRST_SEASON,)).fetchone()
        if expected != sum(map(len, grouped.values())):
            raise DatasetError(
                f"{path.name}: los partidos no cuadran con sus temporadas, "
                "equipos y competiciones"
            )
        return grouped


_SHEET_COLUMNS = {
    "matches": ("match_id", "season_id"),
    "seasons": ("season_id", "season"),
    "match_players": (
        "match_id",
        "team_id",
        "player_id",
        "started",
        "minute_on",
        "minutes_played",
    ),
}
_SHEETS = (
    "SELECT p.match_id, s.season, p.team_id, p.player_id, p.started, "
    "p.minute_on, p.minutes_played FROM match_players p "
    "JOIN matches m USING (match_id) JOIN seasons s USING (season_id)"
)


def _sheet(row: sqlite3.Row) -> SheetEntry:
    match_id, season, team_id, player_id, started, minute_on, minutes = row
    return SheetEntry(
        int(match_id),
        str(season),
        int(team_id),
        int(player_id),
        started == 1,
        None if minute_on is None else int(minute_on),
        None if minutes is None else int(minutes),
    )


def read_sheets(path: Path, seasons: Collection[str]) -> list[SheetEntry]:
    """Who was on each team sheet of these seasons."""
    with _database(path, _SHEET_COLUMNS) as database:
        try:
            return [
                _sheet(row)
                for row in database.execute(_SHEETS)
                if str(row["season"]) in seasons
            ]
        except (TypeError, ValueError):
            raise DatasetError(f"{path.name}: planillas con valores raros") from None


_DETAIL_COLUMNS = {
    **_SHEET_COLUMNS,
    "match_players": (
        *_SHEET_COLUMNS["match_players"],
        "position_code",
        "shirt_number",
    ),
    "player_match_statistics": (
        "match_id",
        "team_id",
        "player_id",
        "minutes_played",
        "goals",
        "assists",
        "own_goals",
        "shots",
        "shots_on_target",
        "key_passes",
        "fouls_committed",
        "fouls_suffered",
        "yellow_cards",
        "red_cards",
        "saves",
        "goals_conceded",
        "offsides",
        "appeared",
        "came_on",
    ),
    "match_team_sheets": ("match_id", "team_id", "formation"),
}
# The statistics kept. xG, big chances and event counts are never read.
_COUNTS = _DETAIL_COLUMNS["player_match_statistics"][4:-2]
_DETAILS = (
    "SELECT p.match_id, s.season, p.team_id, p.player_id, p.started, p.minute_on, "
    "p.position_code, p.shirt_number, p.minutes_played AS sheet_minutes, "
    "t.minutes_played, t.appeared, t.came_on, f.formation, "
    f"{', '.join(f't.{c}' for c in _COUNTS)} "
    "FROM match_players p JOIN matches m USING (match_id) "
    "JOIN seasons s USING (season_id) "
    "LEFT JOIN player_match_statistics t USING (match_id, team_id, player_id) "
    "LEFT JOIN match_team_sheets f USING (match_id, team_id) "
    "ORDER BY p.match_id, p.team_id, p.player_id"
)


def _count(value: Any) -> int | None:
    if value is None or (type(value) is int and value >= 0):
        return value
    raise ValueError("not a count")


def _detail(row: sqlite3.Row) -> dict[str, Any]:
    minutes = row["minutes_played"]
    if minutes is None:
        minutes = row["sheet_minutes"]
    position = row["position_code"]
    return {
        "team_id": int(row["team_id"]),
        "player_id": int(row["player_id"]),
        "started": row["started"] == 1,
        # "SUB" says they were on the bench, not where they play.
        "position": None if position in (None, "SUB") else str(position),
        "shirt_number": _count(row["shirt_number"]),
        "formation": None if row["formation"] is None else str(row["formation"]),
        "appeared": 1 in (row["started"], row["appeared"], row["came_on"])
        or row["minute_on"] is not None,
        "minutes": _count(minutes),
        **{name: _count(row[name]) for name in _COUNTS},
    }


def read_sheet_details(
    path: Path, seasons: Collection[str]
) -> dict[int, list[dict[str, Any]]]:
    """Every player of each team sheet of these seasons, by match id."""
    with _database(path, _DETAIL_COLUMNS) as database:
        found: dict[int, list[dict[str, Any]]] = {}
        try:
            for row in database.execute(_DETAILS):
                if str(row["season"]) in seasons:
                    found.setdefault(int(row["match_id"]), []).append(_detail(row))
        except (TypeError, ValueError):
            raise DatasetError(f"{path.name}: planillas con valores raros") from None
        return found


_PLAYER_COLUMNS = {
    "players": ("player_id", "name", "short_name"),
    "player_merges": ("retired_id", "kept_id"),
}


def read_players(
    path: Path, ids: Collection[int]
) -> tuple[dict[int, tuple[str, str | None]], dict[int, int]]:
    """(name, short name) by kept id for these ids, and retired to kept ids."""
    with _database(path, _PLAYER_COLUMNS) as database:
        merges = dict(database.execute("SELECT retired_id, kept_id FROM player_merges"))
        wanted = {merges.get(i, i) for i in ids}
        found = database.execute("SELECT player_id, name, short_name FROM players")
        names = {
            player_id: (str(name), None if short is None else str(short))
            for player_id, name, short in found
            if player_id in wanted and str(name or "").strip()
        }
        # A teammate without a name could not cast doubt on anyone's link.
        if unnamed := len(wanted - names.keys()):
            raise DatasetError(f"{path.name}: {unnamed} jugador(es) sin nombre")
        return names, merges


_CUP_STAGES = {
    "group stage": Stage.GROUP,
    "league phase": Stage.LEAGUE_PHASE,
    **dict.fromkeys(
        (
            "knockout round playoffs",
            "round of 16",
            "quarterfinals",
            "semifinals",
            "final",
        ),
        Stage.KNOCKOUT,
    ),
}


def _stage(code: str, name: str | None) -> Stage:
    if code.endswith("Q"):
        return Stage.QUALIFYING
    if code in ("CL", "EL"):
        return _CUP_STAGES.get(name or "", Stage.UNKNOWN)
    leagues = {None: Stage.REGULAR_SEASON, "play-off": Stage.RELEGATION}
    return leagues.get(name, Stage.UNKNOWN)


def _pair(row: Mapping[str, Any], column: str) -> Score:
    """column has a {} where the side goes."""
    values = [row[column.format(side)] for side in ("home", "away")]
    if any(v is not None and type(v) is not int for v in values):
        raise InvalidFixture("DQ03", f"{column.format('side')} is not goals")
    return Score(*values)


def _result(row: Mapping[str, Any]) -> tuple[str, Score, Score, Score]:
    """Status code, 90-minute score, extra-time goals and shootout."""
    status = row["status"]
    if status in ("scheduled", "suspended"):
        code = "NS" if status == "scheduled" else "SUSP"
        return code, Score(), Score(), Score()
    if status not in ("played", "awarded"):
        raise InvalidFixture("DQ03", "status is unknown")
    # What happened on the pitch wins over what was awarded later.
    final = _pair(row, "{}_goals_on_pitch")
    if final.home is None:
        if status == "awarded":
            return "AWD", Score(), Score(), Score()
        final = _pair(row, "{}_goals")
    penalties = _pair(row, "shootout_{}_goals")
    regulation, extra, code = final, Score(), "FT"
    if row["extra_time_played"] == 1:
        regulation = _pair(row, "{}_goals_regular_time")
        if regulation.home is None or final.home is None:
            raise InvalidFixture("DQ02", "extra time without a 90-minute score")
        assert regulation.away is not None and final.away is not None
        extra = Score(final.home - regulation.home, final.away - regulation.away)
        code = "AET"
    if penalties.home is not None:
        code = "PEN"
    return code, regulation, extra, penalties


def to_fixture(row: Mapping[str, Any]) -> NormalisedFixture:
    """One stored row, or InvalidFixture."""
    try:
        code = row["competition_code"]
        stage = _stage(code, row["stage"])
        status, regulation, extra, penalties = _result(row)
        kickoff = datetime.fromisoformat(row["kickoff_utc"])
        if kickoff.tzinfo is None:
            raise InvalidFixture("DQ03", "kickoff_utc is not a UTC time")
        if stage is Stage.REGULAR_SEASON:
            round_name = f"Regular Season - {row['matchday']}"
        else:
            round_name = str(row["stage"])
        return NormalisedFixture(
            external_id=str(row["match_id"]),
            league=League(code, row["competition_name"], row["country"]),
            season_label=str(row["season"]),
            home=Team(str(row["home_team_id"]), row["home_name"]),
            away=Team(str(row["away_team_id"]), row["away_name"]),
            kickoff_at=kickoff.astimezone(UTC),
            status=status,
            round=round_name,
            stage=stage,
            venue=None,
            regulation=regulation,
            extra_time=extra,
            penalties=penalties,
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        raise InvalidFixture("DQ03", "row does not have the expected shape") from None


class ElevenFootyParser:
    """RowParserPort. Change the version whenever the output can change."""

    endpoint = ENDPOINT
    version = "eleven_footy-matches-2"
    rules: tuple[tuple[str, str], ...] = (
        ("DQ01", "critical"),
        ("DQ02", "critical"),
        ("DQ03", "critical"),
        ("DQ_CONTROL", "critical"),  # another source denies the result
        ("DQ_STAGE", "warning"),
        ("DQ_UNPLAYED_SCORE", "warning"),  # a score on a match not played
    )

    def __init__(self, contradicted: Collection[str] = ()) -> None:
        self._contradicted = contradicted

    def parse(
        self, response: object, params: Mapping[str, Any], results: int
    ) -> FixtureBatch:
        if not (isinstance(response, list) and len(response) == results):
            rejected = RejectedRow(None, "DQ03", "invalid payload envelope")
            return FixtureBatch((), (rejected,), (), 1, {})
        # The evaluated seasons are stored for team links, never published.
        if not may_create(str(params.get("season")), ELEVEN_FOOTY):
            return FixtureBatch((), (), (), 0, {})
        fixtures: list[NormalisedFixture] = []
        rejected_rows: list[RejectedRow] = []
        warnings: list[RowWarning] = []
        indexes: dict[str, int] = {}
        for index, row in enumerate(response):
            try:
                fixture = to_fixture(row)
                if fixture.external_id in indexes:
                    raise InvalidFixture("DQ01", "repeated match id")
                if fixture.external_id in self._contradicted:
                    raise InvalidFixture("DQ_CONTROL", "the control result differs")
            except InvalidFixture as error:
                rejected_rows.append(RejectedRow(index, error.rule_id, error.reason))
                continue
            indexes[fixture.external_id] = index
            fixtures.append(fixture)
            if fixture.stage is Stage.UNKNOWN:
                warnings.append(RowWarning(index, "DQ_STAGE"))
            if row["status"] == "scheduled" and row["home_goals"] is not None:
                warnings.append(RowWarning(index, "DQ_UNPLAYED_SCORE"))
        return FixtureBatch(
            tuple(fixtures),
            tuple(rejected_rows),
            tuple(warnings),
            len(response),
            indexes,
        )
