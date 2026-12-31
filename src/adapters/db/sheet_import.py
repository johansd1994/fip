"""Players, team sheets and player statistics of 11footy and Open Matchday, all
or nothing.

One bronze payload per match and source. A sheet is published once per payload;
a refused one is quarantined and judged again on the next import.
"""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from src.adapters.db.dataset_import import (
    Matches,
    _link_reviewed,
    _SameTransaction,
)
from src.adapters.db.player_link_queries import stored_fixtures
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore, canonical_json
from src.adapters.db.silver_common import SILVER_LOCK_KEY, execute_many, known_ids
from src.adapters.db.silver_links import EntityLink, link_entities
from src.adapters.db.silver_results import only_fixture, season_fixtures, team_key
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.eleven_footy import to_fixture
from src.adapters.providers.open_matchday import PLAYER_STATS
from src.application.ports import (
    PayloadSource,
    RawPayload,
    RejectedRow,
    RunState,
    StoredPayload,
)
from src.domain.fixtures import InvalidFixture, normalise_name
from src.domain.match_detail import SnapshotKind
from src.domain.player_links import (
    Decision,
    Reason,
    SourceMatch,
    pair_matches,
)
from src.domain.players import is_abbreviated
from src.domain.providers import (
    API_FOOTBALL,
    ELEVEN_FOOTY,
    OPEN_MATCHDAY,
    higher_than,
    may_create,
    priority_rank,
)
from src.domain.sheets import (
    SheetPlayer,
    SourceSheet,
    StoredMatch,
    check_sheet,
    drop_uncollected,
    goals_agree,
    link_by_name,
)

SEASONS = ("2022", "2023", "2024", "2025", "2026")
ENDPOINT = "sheets"
_COMMAND = "datasets import-players"
_DOUBTS = {
    Reason.SEVERAL_CANDIDATES,
    Reason.SHARED_CANDIDATE,
    Reason.CONTRADICTED_BY_ABSENCE,
    Reason.PARTICIPATION_UNKNOWN,
}
_RULES = tuple(
    (rule, "critical")
    for rule in (
        "DQ02",
        "DQ03",
        "DQ_FIXTURE_MATCH",
        "DQ_UNPLAYED",
        "DQ_TEAM",
        "DQ_BOTH_TEAMS",
        "DQ_DUPLICATE",
        "DQ_SCORE",
    )
)
_MINUTES = "games.minutes"
# A full name shown instead of an abbreviated one of any provider.
_FULL_NAME_RANK = -1
# Source field to the code API-Football's statistics already use.
_ELEVEN_STATS = {
    "minutes": _MINUTES,
    "goals": "goals.total",
    "assists": "goals.assists",
    "own_goals": "goals.own",
    "shots": "shots.total",
    "shots_on_target": "shots.on",
    "key_passes": "passes.key",
    "fouls_committed": "fouls.committed",
    "fouls_suffered": "fouls.drawn",
    "yellow_cards": "cards.yellow",
    "red_cards": "cards.red",
    "saves": "goals.saves",
    "goals_conceded": "goals.conceded",
    "offsides": "offsides",
}


@dataclass(frozen=True)
class FootyData:
    matches: Matches
    sheets: Mapping[int, list[dict[str, Any]]]  # player rows by match id
    names: Mapping[int, str]  # by kept player id
    merges: Mapping[int, int]  # retired to kept
    release: str


@dataclass(frozen=True)
class MatchdayData:
    appearances: Mapping[int, list[dict[str, Any]]]  # by API-Football league id
    season: int
    release: str  # commit
    aliases: Mapping[int, Mapping[str, str]]  # reviewed team spellings, by league


@dataclass
class Tally:
    """One competition, season and provider."""

    matches: int = 0
    covered: int = 0  # left to a higher provider
    # Players of a higher source: API-Football's for 11footy, 11footy's otherwise.
    linked: set[int] = field(default_factory=set)
    new: set[int] = field(default_factory=set)
    doubtful: set[int] = field(default_factory=set)
    statistics: int = 0
    goal_mismatches: int = 0  # left as the source has them
    quarantined: Counter = field(default_factory=Counter)


@dataclass(frozen=True)
class SheetReport:
    tallies: dict[tuple[str, str, str], Tally]  # competition, season, provider
    links: int  # stored players linked in this run
    matches_linked: int  # stored matches given the source's id
    created: int
    reviews: int
    unlinked: list[str]  # Open Matchday team names, as league id:name


@dataclass(frozen=True)
class _Fixture:
    fixture_id: int
    season_id: int
    season: str
    league: int  # API-Football id
    competition: str
    home_id: int
    away_id: int
    kickoff_at: datetime
    result: StoredMatch


@dataclass
class _Match:
    """One match of one source, judged."""

    provider: str
    params: dict[str, int | str]
    response: list[Any]
    fixture: _Fixture | None = None
    sheet: SourceSheet | None = None
    teams: dict[str, int] = field(default_factory=dict)  # source team to ours
    error: InvalidFixture | None = None
    competition: str = ""
    payload_id: UUID | None = None
    covered: bool = False  # a higher provider has its detail: nothing is written


def _uncovered(matches: Sequence[_Match]) -> list[_Match]:
    return [m for m in matches if not m.covered]


_FIXTURES = """
SELECT f.fixture_id, f.season_id, s.label, l.external_id::int AS league,
    g.name, f.home_team_id, f.away_team_id, r.kickoff_at, r.status,
    r.ft_home, r.ft_away, r.et_home, r.et_away
FROM silver.fixtures f
JOIN silver.seasons s USING (season_id)
JOIN silver.leagues g USING (league_id)
JOIN silver.league_external_ids l
    ON l.league_id = s.league_id AND l.provider = :provider
JOIN silver.current_fixture_revisions r USING (fixture_id)
WHERE s.label = ANY(:seasons)
"""


def _fixtures(connection: Connection) -> dict[int, _Fixture]:
    found = connection.execute(
        text(_FIXTURES), {"provider": API_FOOTBALL, "seasons": list(SEASONS)}
    )
    return {
        row.fixture_id: _Fixture(
            row.fixture_id,
            row.season_id,
            row.label,
            row.league,
            row.name,
            row.home_team_id,
            row.away_team_id,
            row.kickoff_at,
            StoredMatch(row.status, row.ft_home, row.ft_away, row.et_home, row.et_away),
        )
        for row in found
    }


def _judge(found: _Match, sheet: SourceSheet) -> None:
    home = found.teams.get(sheet.home)
    away = found.teams.get(sheet.away)
    if home is None or away is None:
        raise InvalidFixture("DQ_TEAM", "a team is not linked")
    fixture = found.fixture
    if fixture is None:
        raise InvalidFixture("DQ_FIXTURE_MATCH", "the match is not stored")
    if (home, away) != (fixture.home_id, fixture.away_id):
        raise InvalidFixture("DQ_TEAM", "the teams differ from the stored match")
    check_sheet(sheet, fixture.result)
    found.sheet = sheet


def _pair_evaluated(
    connection: Connection, footy: FootyData, rows: Mapping[int, tuple]
) -> dict[int, int]:
    """The stored match of each sheet of an evaluated season that has no id yet.

    The match import never links those seasons: only their id is added here.
    """
    wanted = {
        match_id: found
        for match_id, found in rows.items()
        if match_id in footy.sheets and not may_create(found[1], ELEVEN_FOOTY)
    }
    linked = known_ids(connection, "fixture", ELEVEN_FOOTY, [str(i) for i in wanted])
    teams = known_ids(
        connection,
        "team",
        ELEVEN_FOOTY,
        list(
            {
                str(row[f"{s}_team_id"])
                for _, _, row in wanted.values()
                for s in ("home", "away")
            }
        ),
    )
    leagues = known_ids(
        connection, "league", ELEVEN_FOOTY, list({c for c, _, _ in wanted.values()})
    )
    source = []
    for match_id, (code, season, row) in wanted.items():
        try:
            found = to_fixture(row)
        except InvalidFixture:
            continue  # judged, and refused, with its sheet
        home = teams.get(found.home.external_id)
        away = teams.get(found.away.external_id)
        if str(match_id) not in linked and code in leagues and home and away:
            source.append(
                SourceMatch(
                    match_id,
                    leagues[code],
                    season,
                    home,
                    away,
                    found.kickoff_at,
                    found.stage,
                )
            )
    taken = set(
        connection.execute(
            text(
                "SELECT fixture_id FROM silver.fixture_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": ELEVEN_FOOTY},
        ).scalars()
    )
    stored = stored_fixtures(connection, {match.season for match in source})
    return pair_matches(source, [f for f in stored if f.fixture_id not in taken])


def _link_paired(
    connection: Connection, matches: Sequence[_Match], paired: Mapping[int, int]
) -> int:
    """Only a sheet that agrees with its match gives it the id."""
    links = [
        EntityLink(
            "fixture",
            str(match.params["fixture"]),
            match.fixture.fixture_id,
            "season_and_teams",
            {"season": match.params["season"]},
        )
        for match in matches
        if match.fixture and not match.error and int(match.params["fixture"]) in paired
    ]
    link_entities(connection, ELEVEN_FOOTY, links)
    return len(links)


def _eleven_matches(
    connection: Connection, footy: FootyData, fixtures: Mapping[int, _Fixture]
) -> tuple[list[_Match], int]:
    """Every sheet of the files and how many stored matches gained an id."""
    rows = {
        row["match_id"]: (code, str(season), row)
        for (code, season), found in footy.matches.items()
        if str(season) in SEASONS
        for row in found
    }
    ids = [str(i) for i in footy.sheets if i in rows]
    stored = known_ids(connection, "fixture", ELEVEN_FOOTY, ids)
    paired = _pair_evaluated(connection, footy, rows)
    stored |= {str(match_id): fixture for match_id, fixture in paired.items()}
    # Player statistics of a higher provider keep the match to themselves.
    covered = set(
        connection.execute(
            text(
                "SELECT fixture_id FROM silver.snapshots "
                "WHERE kind = 'players' AND provider = ANY(:providers)"
            ),
            {"providers": list(higher_than(ELEVEN_FOOTY))},
        ).scalars()
    )
    teams = known_ids(
        connection,
        "team",
        ELEVEN_FOOTY,
        list(
            {
                str(r[f"{s}_team_id"])
                for _, _, r in rows.values()
                for s in ("home", "away")
            }
        ),
    )
    matches = []
    for match_id in sorted(footy.sheets):
        if match_id not in rows:
            continue  # another season
        code, season, row = rows[match_id]
        # Named in place: a copy of every row costs hundreds of megabytes.
        players = footy.sheets[match_id]
        for p in players:
            p["name"] = footy.names[footy.merges.get(p["player_id"], p["player_id"])]
        found = _Match(
            ELEVEN_FOOTY,
            {
                "fixture": str(match_id),
                "competition": code,
                "season": int(season),
                "release": footy.release,
            },
            [{"match": row, "players": players}],
            fixtures.get(stored.get(str(match_id), -1)),
            teams=teams,
            competition=code,
        )
        found.covered = bool(found.fixture and found.fixture.fixture_id in covered)
        try:
            _judge(found, _eleven_sheet(match_id, row, players, footy.merges))
        except InvalidFixture as error:
            found.error = error
            found.covered = False  # refused like any other, so the reason is kept
        matches.append(found)
    return matches, _link_paired(connection, matches, paired)


def _eleven_sheet(
    match_id: int,
    row: Mapping[str, Any],
    players: Sequence[Mapping[str, Any]],
    merges: Mapping[int, int],
) -> SourceSheet:
    source = to_fixture(row)
    regulation, extra = source.regulation, source.extra_time
    if regulation.home is None or regulation.away is None:
        raise InvalidFixture("DQ_UNPLAYED", "the source has no score")
    return SourceSheet(
        str(match_id),
        source.home.external_id,
        source.away.external_id,
        (regulation.home + (extra.home or 0), regulation.away + (extra.away or 0)),
        drop_uncollected(
            tuple(
                SheetPlayer(
                    str(merges.get(p["player_id"], p["player_id"])),
                    str(p["team_id"]),
                    p["name"],
                    p["started"],
                    p["position"],
                    p["shirt_number"],
                    p["formation"],
                    p["appeared"],
                    {
                        code: p[source_name]
                        for source_name, code in _ELEVEN_STATS.items()
                        if p[source_name] is not None
                    },
                )
                for p in players
            )
        ),
    )


def _matchday_player(row: Mapping[str, Any]) -> SheetPlayer:
    keeper = row["position"] == "G" or bool(row["saves"])
    return SheetPlayer(
        row["player_id"],
        row["home" if row["side"] == "H" else "away"],
        row["name"],
        row["starter"] == "1",
        None if row["position"] in ("", "SUB") else row["position"],
        None,
        None,
        True,
        {
            code: row[column]
            for column, code in PLAYER_STATS.items()
            # Outfield players carry a zero of saves: not a count of theirs.
            if row[column] is not None and (keeper or column != "saves")
        },
    )


def _matchday_matches(
    connection: Connection, matchday: MatchdayData, fixtures: Mapping[int, _Fixture]
) -> tuple[list[_Match], list[str]]:
    """Every match of the player files and the team names that are not linked."""
    covered = set(
        connection.execute(
            text(
                "SELECT fixture_id FROM silver.snapshots "
                "WHERE kind IN ('lineups', 'players') AND provider = ANY(:providers)"
            ),
            {"providers": list(higher_than(OPEN_MATCHDAY))},
        ).scalars()
    )
    matches: list[_Match] = []
    unlinked: list[str] = []
    for league, rows in matchday.appearances.items():
        aliases = matchday.aliases.get(league, {})
        keys = {
            name: team_key(league, aliases.get(name, name))
            for row in rows
            for name in (row["home"], row["away"])
        }
        # The links import-results made, by competition.
        known = known_ids(connection, "team", OPEN_MATCHDAY, list(keys.values()))
        teams = {name: known[key] for name, key in keys.items() if key in known}
        unlinked += sorted(team_key(league, name) for name in keys.keys() - teams)
        crossings: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        for stored in season_fixtures(connection, league, str(matchday.season)):
            crossings[stored["home_team_id"], stored["away_team_id"]].append(stored)
        grouped: dict[tuple[str, str, str], list] = defaultdict(list)
        for row in rows:
            grouped[row["date"], row["home"], row["away"]].append(row)
        for (day, home, away), players in sorted(grouped.items()):
            pair = teams.get(home, 0), teams.get(away, 0)
            one = only_fixture(crossings.get(pair, []), date.fromisoformat(day))
            fixture = fixtures[one["fixture_id"]] if one else None
            matches.append(
                _Match(
                    OPEN_MATCHDAY,
                    {
                        "fixture": f"{league}:{day}:{home}:{away}",
                        "season": matchday.season,
                        "release": matchday.release,
                    },
                    players,
                    fixture,
                    teams={n: teams[n] for n in (home, away) if n in teams},
                    competition=str(league),
                    covered=fixture is not None and fixture.fixture_id in covered,
                )
            )
    # Two spellings of one match would be two sheets of it.
    rows_of = Counter(m.fixture.fixture_id for m in matches if m.fixture)
    for match in matches:
        home, away = match.response[0]["home"], match.response[0]["away"]
        try:
            if len(match.teams) != 2:
                raise InvalidFixture("DQ_TEAM", "a team name is not linked")
            if match.fixture is None:
                raise InvalidFixture("DQ_FIXTURE_MATCH", "not exactly one fixture")
            if rows_of[match.fixture.fixture_id] > 1:
                raise InvalidFixture("DQ_DUPLICATE", "the match is listed twice")
            result = match.fixture.result
            # The player files give no score: goals are counted against ours.
            score = (
                (result.ft_home or 0) + (result.et_home or 0),
                (result.ft_away or 0) + (result.et_away or 0),
            )
            players = drop_uncollected(tuple(map(_matchday_player, match.response)))
            identity = str(match.params["fixture"])
            _judge(match, SourceSheet(identity, home, away, score, players))
        except InvalidFixture as error:
            match.error = error
    return matches, unlinked


class _Bronze:
    """One payload per match, stored only when its content changed."""

    def __init__(self, connection: Connection, observed_at: datetime) -> None:
        self._connection = connection
        self._observed_at = observed_at
        bound: Any = _SameTransaction(connection)
        self.raw = PostgresRawPayloadStore(bound)
        self.runs: dict[str, tuple[UUID, int]] = {}  # run and payloads stored

    def save(self, provider: str, matches: Sequence[_Match]) -> None:
        latest = self._latest(provider)
        changed = []
        for match in matches:
            content = canonical_json(match.response).encode()
            stored = latest.get(self._key(provider, match.params), (None,))[0]
            if stored != hashlib.sha256(content).hexdigest():
                changed.append(match)
        if changed:
            run_id = self.raw.start_run(provider, _COMMAND)
            self.runs[provider] = run_id, len(changed)
            self.raw.save_all(
                run_id,
                [
                    RawPayload(
                        provider,
                        ENDPOINT,
                        match.params,
                        self._observed_at,
                        PayloadSource.LOCAL_IMPORT,
                        len(match.response),
                        match.response,
                    )
                    for match in changed
                ],
            )
            latest = self._latest(provider)
        for match in matches:
            match.payload_id = latest[self._key(provider, match.params)][1]

    @staticmethod
    def _key(provider: str, params: Mapping[str, Any]) -> str:
        # Open Matchday has a new commit every day: only new content is stored.
        if provider == OPEN_MATCHDAY:
            params = {k: v for k, v in params.items() if k != "release"}
        return canonical_json(params)

    def _latest(self, provider: str) -> dict[str, tuple[str, UUID]]:
        found = self._connection.execute(
            text(
                "SELECT canonical_params, sha256, payload_id FROM bronze.raw_payloads "
                "WHERE provider = :provider AND endpoint = :endpoint "
                "ORDER BY observed_at"
            ),
            {"provider": provider, "endpoint": ENDPOINT},
        )
        return {
            self._key(provider, params): (sha256, payload_id)
            for params, sha256, payload_id in found
        }


class _SheetStore(PostgresSnapshotStore):
    """The writing of the snapshot store, for sheets this module has judged.

    Rows are gathered and copied in bulk: call flush() before reading them.
    """

    _BUFFER = 100_000

    def __init__(self, engine: Engine) -> None:
        super().__init__(engine)
        self._rows: dict[tuple[str, tuple[str, ...]], list[tuple]] = defaultdict(list)

    def _insert_rows(
        self,
        connection: Connection,
        table: str,
        columns: tuple[str, ...],
        records: list[dict[str, Any]],
    ) -> None:
        rows = self._rows[table, columns]
        rows += [tuple(record[column] for column in columns) for record in records]
        if len(rows) >= self._BUFFER:
            self.flush(connection)

    def flush(self, connection: Connection) -> None:
        driver: Any = connection.connection.driver_connection
        with driver.cursor() as cursor:
            for (table, columns), rows in self._rows.items():
                if not rows:
                    continue
                statement = f"COPY {table} ({', '.join(columns)}) FROM STDIN"
                with cursor.copy(statement) as copy:
                    for row in rows:
                        copy.write_row(row)
                rows.clear()

    def publish_names(
        self,
        connection: Connection,
        provider: str,
        observed_at: datetime,
        matches: Sequence[_Match],
    ) -> tuple[dict[str, int], int]:
        """Creates the unknown players. Returns ids by external id and how many."""
        sightings: dict[tuple[str, str], datetime] = {}
        for match in matches:
            if match.sheet is None or match.fixture is None:
                continue
            kickoff = match.fixture.kickoff_at
            for player in match.sheet.players:
                key = player.external_id, player.name
                sightings[key] = max(sightings.get(key, kickoff), kickoff)
        externals = list({external for external, _ in sightings})
        ids = known_ids(connection, "player", provider, externals)
        stored = set(
            connection.execute(
                text(
                    "SELECT e.external_id, n.name FROM silver.player_external_ids e "
                    "JOIN silver.player_names n USING (player_id) "
                    "WHERE e.provider = :provider"
                ),
                {"provider": provider},
            ).tuples()
        )
        # A name already on record is left as it was: a repeat changes nothing.
        new = {k: v for k, v in sightings.items() if k not in stored}
        if not new:
            return ids, 0
        added, created = self._publish_names(
            connection, "player", provider, observed_at, new
        )
        return ids | added, created

    def publish_sheet(
        self,
        connection: Connection,
        match: _Match,
        players: Mapping[str, int],
        observed_at: datetime,
        published: set[tuple[UUID, str]],
    ) -> set[SnapshotKind]:
        sheet, fixture = match.sheet, match.fixture
        assert sheet and fixture and match.payload_id
        lineups: list[dict[str, Any]] = []
        statistics: list[dict[str, Any]] = []
        for number, player in enumerate(sheet.players):
            row = {
                "fixture_id": fixture.fixture_id,
                "team_id": match.teams[player.team_external_id],
                "player_id": players[player.external_id],
            }
            lineups.append(
                row
                | {
                    "row_no": number,
                    "is_starter": player.is_starter,
                    "position": player.position,
                    "shirt_number": player.shirt_number,
                    "grid": None,
                    "formation": player.formation,
                }
            )
            if player.appeared:
                for code, value in player.stats.items():
                    statistics.append(
                        row
                        | {
                            "row_no": len(statistics),
                            "stat_code": code,
                            "value": value,
                            "unit": "minutes" if code == _MINUTES else "count",
                        }
                    )
        payload = StoredPayload(
            match.payload_id, observed_at, match.params, len(match.response), None
        )
        added = set()
        for kind, records in (
            (SnapshotKind.LINEUPS, lineups),
            (SnapshotKind.PLAYERS, statistics),
        ):
            version = f"{match.provider}-{kind.value}-1"
            if records and (match.payload_id, version) not in published:
                self._publish_snapshot(
                    connection,
                    match.provider,
                    version,
                    payload,
                    kind,
                    None,
                    fixture.fixture_id,
                    records,
                )
                added.add(kind)
        return added

    def settle(
        self, connection: Connection, provider: str, matches: Sequence[_Match]
    ) -> None:
        """Closes what earlier payloads of these matches left: the new one, or
        the higher source that covers the match, takes their place."""
        connection.execute(
            text(
                "UPDATE bronze.quarantine q SET resolved_at = clock_timestamp() "
                "FROM bronze.raw_payloads p WHERE p.payload_id = q.payload_id "
                "AND q.resolved_at IS NULL AND q.parser_version = :version "
                "AND p.canonical_params->>'fixture' = ANY(:fixtures) "
                "AND q.payload_id <> ALL(CAST(:payloads AS uuid[]))"
            ),
            {
                "version": f"{provider}-sheets-1",
                "fixtures": [str(m.params["fixture"]) for m in matches],
                "payloads": [m.payload_id for m in matches if m.payload_id],
            },
        )

    def quarantine(
        self, connection: Connection, provider: str, matches: Sequence[_Match]
    ) -> None:
        self.settle(connection, provider, matches)
        unresolved = set(
            connection.execute(
                text(
                    "SELECT payload_id FROM bronze.quarantine "
                    "WHERE resolved_at IS NULL"
                )
            ).scalars()
        )
        for match in matches:
            error = match.error
            if error is None and match.payload_id not in unresolved:
                continue
            assert match.payload_id
            rejected = (
                []
                if error is None
                else [RejectedRow(None, error.rule_id, error.reason)]
            )
            payload = StoredPayload(match.payload_id, datetime.now(UTC), {}, 1, None)
            self._quarantine(connection, f"{provider}-sheets-1", payload, rejected)

    def quality(
        self, connection: Connection, run_id: UUID, matches: Sequence[_Match]
    ) -> None:
        rejected = [
            RejectedRow(None, m.error.rule_id, m.error.reason)
            for m in matches
            if m.error
        ]
        batch: Any = type("Batch", (), {"row_count": len(matches), "warnings": ()})()
        parser: Any = type("Rules", (), {"rules": _RULES})()
        self._record_quality(connection, run_id, parser, batch, rejected)

    def coverage(
        self, connection: Connection, added: set[tuple[str, int, SnapshotKind]]
    ) -> None:
        for provider, season_id, kind in sorted(added):
            self._publish_coverage(connection, provider, season_id, kind)


def _link_stored(connection: Connection, decisions: Sequence[Decision]) -> int:
    """Writes the links of the reviewed rule that are not there yet."""
    found = connection.execute(
        text(
            "SELECT external_id, player_id FROM silver.player_external_ids "
            "WHERE provider = :provider"
        ),
        {"provider": ELEVEN_FOOTY},
    ).all()
    taken = {external for external, _ in found}
    linked = {player_id for _, player_id in found}
    links = [
        EntityLink(
            "player",
            str(d.candidate_id),
            d.player_id,
            str(d.method),
            {"candidates": len(d.candidates)},
        )
        for d in decisions
        if d.reason is None
        and str(d.candidate_id) not in taken
        and d.player_id not in linked
    ]
    link_entities(connection, ELEVEN_FOOTY, links)
    return len(links)


def _show_full_names(
    connection: Connection, footy: FootyData, observed_at: datetime
) -> None:
    """A linked player stored with an initial takes the source's full name. The
    other name is kept: both can be searched."""
    linked = connection.execute(
        text(
            "SELECT e.external_id::int, p.player_id, p.name "
            "FROM silver.player_external_ids e "
            "JOIN silver.players p USING (player_id) "
            "WHERE e.provider = :provider AND EXISTS (SELECT 1 "
            "FROM silver.player_external_ids a WHERE a.player_id = e.player_id "
            "AND a.provider = :primary) ORDER BY e.external_id"
        ),
        {"provider": ELEVEN_FOOTY, "primary": API_FOOTBALL},
    )
    shown = []
    for external, player_id, name in linked:
        full = footy.names.get(footy.merges.get(external, external))
        if full and is_abbreviated(name) and not is_abbreviated(full):
            shown.append(
                {
                    "id": player_id,
                    "old": name,
                    "full": full,
                    "normalized": normalise_name(full),
                    "observed": observed_at,
                    "rank": _FULL_NAME_RANK,
                }
            )
    execute_many(
        connection,
        text(
            "INSERT INTO silver.player_names (player_id, name, normalized_name, "
            "latest_kickoff_at, latest_observed_at, name_rank) "
            "SELECT player_id, :full, :normalized, latest_kickoff_at, :observed, "
            ":rank FROM silver.player_names WHERE player_id = :id AND name = :old "
            "ON CONFLICT (player_id, name) DO UPDATE SET name_rank = :rank "
            "WHERE player_names.name_rank > 0"
        ),
        shown,
    )
    _rename(connection, [row["id"] for row in shown])


def _rename(connection: Connection, players: Sequence[int]) -> None:
    """The name shown, chosen as the snapshot store chooses it."""
    connection.execute(
        text(
            "UPDATE silver.players p SET name = n.name FROM ("
            "SELECT DISTINCT ON (player_id) player_id, name "
            "FROM silver.player_names WHERE player_id = ANY(:ids) "
            "ORDER BY player_id, name_rank, latest_kickoff_at DESC, "
            "latest_observed_at DESC, name) n "
            "WHERE p.player_id = n.player_id AND p.name <> n.name"
        ),
        {"ids": list(players)},
    )


def _link_matchday(
    connection: Connection,
    matches: Sequence[_Match],
    eleven: Sequence[_Match],
    ids: Mapping[str, int],
    season: str,
) -> dict[str, tuple[int, ...]]:
    """Links by full name to the 11footy sheets of the same team and season.
    Returns the namesakes of the players left apart."""
    # Every player of the files counts for one to one, covered matches included.
    seen: dict[str, tuple[str, set[int]]] = {}
    written: set[str] = set()
    for match in matches:
        for row in match.response:
            team = match.teams.get(row["home" if row["side"] == "H" else "away"])
            if team is not None:
                seen.setdefault(row["player_id"], (row["name"], set()))[1].add(team)
        if match.sheet and not match.covered:
            written.update(p.external_id for p in match.sheet.players)
    known = known_ids(connection, "player", OPEN_MATCHDAY, list(seen))
    taken = set(
        connection.execute(
            text(
                "SELECT player_id FROM silver.player_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": OPEN_MATCHDAY},
        ).scalars()
    )
    squads: dict[int, dict[int, str]] = defaultdict(dict)  # of this season
    earlier: dict[int, dict[int, str]] = defaultdict(dict)
    for match in eleven:
        if match.sheet:
            of = squads if str(match.params["season"]) == season else earlier
            for player in match.sheet.players:
                team = match.teams[player.team_external_id]
                of[team][ids[player.external_id]] = player.name
    unknown = {key: value for key, value in seen.items() if key not in known}
    linked, doubtful = link_by_name(unknown, squads, taken, earlier)
    link_entities(
        connection,
        OPEN_MATCHDAY,
        [
            EntityLink(
                "player",
                key,
                player_id,
                "full_name",
                {"team_ids": sorted(unknown[key][1]), "season": season},
            )
            for key, player_id in linked.items()
            if key in written
        ],
    )
    return {k: v for k, v in doubtful.items() if k in written}


def _open_reviews(
    connection: Connection,
    pairs: Sequence[tuple[int, int, str, UUID]],  # two players, name, payload
) -> int:
    before = connection.execute(
        text("SELECT count(*) FROM metadata.mapping_reviews")
    ).scalar_one()
    execute_many(
        connection,
        text(
            "INSERT INTO metadata.mapping_reviews (entity_type, first_id, "
            "second_id, normalized_name, payload_id, created_at) VALUES "
            "('player', :first, :second, :name, :payload, now()) "
            "ON CONFLICT (entity_type, first_id, second_id) DO NOTHING"
        ),
        [
            {
                "first": min(one, other),
                "second": max(one, other),
                "name": name,
                "payload": payload,
            }
            for one, other, name, payload in pairs
        ],
    )
    after = connection.execute(
        text("SELECT count(*) FROM metadata.mapping_reviews")
    ).scalar_one()
    return after - before


def _sightings(
    matches: Sequence[_Match], ids: Mapping[str, Mapping[str, int]]
) -> dict[int, tuple[str, UUID]]:
    """Player to the name and payload of a sheet that lists them."""
    found: dict[int, tuple[str, UUID]] = {}
    for match in matches:
        if match.sheet and match.payload_id:
            for player in match.sheet.players:
                found.setdefault(
                    ids[match.provider][player.external_id],
                    (normalise_name(player.name), match.payload_id),
                )
    return found


def _doubts(
    connection: Connection,
    decisions: Sequence[Decision],
    namesakes: Mapping[str, tuple[int, ...]],  # by Open Matchday player
    matches: Sequence[_Match],
    ids: Mapping[str, Mapping[str, int]],
) -> int:
    """A doubtful player stays apart, with a review against each namesake."""
    api = set(
        connection.execute(
            text(
                "SELECT player_id FROM silver.player_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": API_FOOTBALL},
        ).scalars()
    )
    seen = _sightings(matches, ids)
    pairs = []
    for decision in decisions:
        if decision.reason not in _DOUBTS:
            continue
        for candidate in decision.candidates:
            other = ids[ELEVEN_FOOTY].get(str(candidate))
            if other in seen and other not in api and other != decision.player_id:
                pairs.append((decision.player_id, other, *seen[other]))
    for key, others in namesakes.items():
        player_id = ids[OPEN_MATCHDAY][key]
        pairs += [
            (player_id, other, *seen[player_id])
            for other in others
            if other != player_id
        ]
    return _open_reviews(connection, pairs)


def _tally(
    connection: Connection,
    matches: Sequence[_Match],
    ids: Mapping[str, Mapping[str, int]],
    leagues: Mapping[str, int],
) -> dict[tuple[str, str, str], Tally]:
    """From the sheets and the stored state, so a repeat reports the same."""
    holders: dict[str, set[int]] = defaultdict(set)  # provider to its players
    for provider, player_id in connection.execute(
        text("SELECT provider, player_id FROM silver.player_external_ids")
    ):
        holders[provider].add(player_id)
    reviewed = {
        player_id
        for pair in connection.execute(
            text(
                "SELECT first_id, second_id FROM metadata.mapping_reviews "
                "WHERE entity_type = 'player' AND decision IS NULL"
            )
        )
        for player_id in pair
    }
    names = dict(
        connection.execute(
            text(
                "SELECT l.external_id::int, g.name FROM silver.league_external_ids l "
                "JOIN silver.leagues g USING (league_id) WHERE l.provider = :provider"
            ),
            {"provider": API_FOOTBALL},
        )
        .tuples()
        .all()
    )
    found: dict[tuple[str, str, str], Tally] = defaultdict(Tally)
    for match in matches:
        if match.provider == OPEN_MATCHDAY:
            league, higher = int(match.competition), ELEVEN_FOOTY
        else:
            league, higher = leagues.get(match.competition, 0), API_FOOTBALL
        competition = names.get(league, match.competition)
        tally = found[competition, str(match.params["season"]), match.provider]
        if match.covered:
            tally.covered += 1
            continue
        if match.error:
            tally.quarantined[match.error.rule_id] += 1
            continue
        assert match.sheet
        tally.matches += 1
        tally.goal_mismatches += goals_agree(match.sheet) is False
        for player in match.sheet.players:
            if player.appeared:
                tally.statistics += len(player.stats)
            player_id = ids[match.provider][player.external_id]
            if player_id in holders[higher]:
                tally.linked.add(player_id)
            else:
                tally.new.add(player_id)
                if player_id in reviewed:
                    tally.doubtful.add(player_id)
    return dict(sorted(found.items()))


def import_sheets(
    engine: Engine,
    footy: FootyData,
    matchday: MatchdayData | None,
    leagues: Mapping[str, int],
    pairs: Mapping[str, int],
    decide: Callable[[Connection], Sequence[Decision]],
    observed_at: datetime,
    *,
    apply: bool,
) -> SheetReport:
    """Without apply everything is done and then rolled back.

    pairs: reviewed team pairs, 11footy id to API-Football id.
    decide: the reviewed link rule over the stored players.
    """
    with engine.connect().execution_options(
        isolation_level="READ COMMITTED"
    ) as connection:
        transaction = connection.begin()
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        bound: Any = _SameTransaction(connection)
        store = _SheetStore(bound)
        bronze = _Bronze(connection, observed_at)
        published = set(
            connection.execute(
                text("SELECT payload_id, parser_version FROM silver.snapshots")
            ).tuples()
        )
        added: set[tuple[str, int, SnapshotKind]] = set()
        ids: dict[str, Mapping[str, int]] = {}
        created = 0

        def publish(provider: str, matches: Sequence[_Match]) -> None:
            nonlocal created
            bronze.save(provider, matches)
            ids[provider], new = store.publish_names(
                connection, provider, observed_at, matches
            )
            created += new
            for match in matches:
                if match.error is None:
                    assert match.fixture
                    for kind in store.publish_sheet(
                        connection, match, ids[provider], observed_at, published
                    ):
                        added.add((provider, match.fixture.season_id, kind))
            store.quarantine(connection, provider, matches)

        _link_reviewed(connection, pairs)
        fixtures = _fixtures(connection)
        decisions = decide(connection)
        links = _link_stored(connection, decisions)
        eleven, matches_linked = _eleven_matches(connection, footy, fixtures)
        publish(ELEVEN_FOOTY, _uncovered(eleven))
        store.settle(connection, ELEVEN_FOOTY, [m for m in eleven if m.covered])

        others: list[_Match] = []
        unlinked: list[str] = []
        namesakes: dict[str, tuple[int, ...]] = {}
        if matchday is not None:
            # After the 11footy sheets: it only fills the matches they lack.
            others, unlinked = _matchday_matches(connection, matchday, fixtures)
            namesakes = _link_matchday(
                connection,
                others,
                _uncovered(eleven),
                ids[ELEVEN_FOOTY],
                str(matchday.season),
            )
            publish(OPEN_MATCHDAY, _uncovered(others))
            store.settle(connection, OPEN_MATCHDAY, [m for m in others if m.covered])

        written = _uncovered([*eleven, *others])
        _show_full_names(connection, footy, observed_at)
        reviews = _doubts(connection, decisions, namesakes, written, ids)
        store.flush(connection)
        store.coverage(connection, added)
        for provider, (run_id, stored) in bronze.runs.items():
            store.quality(
                connection, run_id, [m for m in written if m.provider == provider]
            )
            bronze.raw.finish_run(run_id, RunState.SUCCEEDED, 0, stored)
        report = SheetReport(
            _tally(connection, [*eleven, *others], ids, leagues),
            links,
            matches_linked,
            created,
            reviews,
            unlinked,
        )
        if apply:
            transaction.commit()
        else:
            transaction.rollback()
    return report


def unlink_player(engine: Engine, player_id: int, *, apply: bool) -> tuple[int, int]:
    """Moves what was linked to this player to a new one, so the link is undone
    and never made again. Returns (the new player or 0, ids moved)."""
    with engine.connect().execution_options(
        isolation_level="READ COMMITTED"
    ) as connection:
        transaction = connection.begin()
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        externals = connection.execute(
            text(
                "SELECT provider, external_id FROM silver.player_external_ids "
                "WHERE player_id = :id"
            ),
            {"id": player_id},
        ).all()
        # The stored player keeps only what its highest source said.
        moving = [ELEVEN_FOOTY, OPEN_MATCHDAY]
        if API_FOOTBALL not in {provider for provider, _ in externals}:
            moving = moving[1:]
        moved = [external for external in externals if external[0] in moving]
        if not moved or len(moved) == len(externals):
            transaction.rollback()
            return 0, 0
        params: dict[str, Any] = {"id": player_id, "providers": moving}
        new = connection.execute(
            text(
                "INSERT INTO silver.players (name) SELECT coalesce("
                "(SELECT name FROM silver.player_names WHERE player_id = :id "
                "AND name_rank <> 0 ORDER BY name_rank, latest_kickoff_at DESC, name "
                "LIMIT 1), name) FROM silver.players WHERE player_id = :id "
                "RETURNING player_id"
            ),
            params,
        ).scalar_one()
        params |= {"new": new, "rank": priority_rank(moving[0])}
        for statement in (
            # The names only the lower sources gave leave with them.
            "UPDATE silver.player_names SET player_id = :new WHERE player_id = :id "
            "AND (name_rank < 0 OR name_rank >= :rank)",
            # On its own player, a full name ranks as any of its source.
            "UPDATE silver.player_names SET name_rank = :rank "
            "WHERE player_id = :new AND name_rank < 0",
            "INSERT INTO silver.player_names SELECT (jsonb_populate_record(n, "
            "jsonb_build_object('player_id', CAST(:new AS bigint)))).* "
            "FROM silver.player_names n JOIN silver.players p ON p.player_id = :new "
            "AND p.name = n.name WHERE n.player_id = :id ON CONFLICT DO NOTHING",
            "UPDATE silver.player_external_ids SET player_id = :new "
            "WHERE player_id = :id AND provider = ANY(:providers)",
            "UPDATE metadata.entity_links SET entity_id = :new, "
            "method = 'manual_unlink', evidence = jsonb_build_object("
            "'previous_player_id', CAST(:id AS bigint), 'method', method) "
            "WHERE entity_type = 'player' AND entity_id = :id "
            "AND provider = ANY(:providers)",
            *(
                f"UPDATE silver.{table} SET player_id = :new "
                "WHERE player_id = :id AND snapshot_id IN (SELECT snapshot_id "
                "FROM silver.snapshots WHERE provider = ANY(:providers))"
                for table in ("fixture_lineups", "player_statistics")
            ),
        ):
            connection.execute(text(statement), params)
        _rename(connection, [player_id])
        if apply:
            transaction.commit()
        else:
            transaction.rollback()
    return new, len(moved)
