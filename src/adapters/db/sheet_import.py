"""Players, team sheets and player statistics of 11footy, all or nothing.

One bronze payload per match. A sheet is published once per payload;
a refused one is quarantined and judged again on the next import.
"""

import hashlib
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from src.adapters.db.dataset_import import Matches, _SameTransaction
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore, canonical_json
from src.adapters.db.silver_common import SILVER_LOCK_KEY, execute_many, known_ids
from src.adapters.db.silver_links import EntityLink, link_entities
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.eleven_footy import to_fixture
from src.application.ports import (
    PayloadSource,
    RawPayload,
    RejectedRow,
    RunState,
    StoredPayload,
)
from src.domain.fixtures import InvalidFixture, normalise_name
from src.domain.match_detail import SnapshotKind
from src.domain.player_links import Decision, Reason
from src.domain.players import is_abbreviated
from src.domain.providers import API_FOOTBALL, ELEVEN_FOOTY, priority_rank
from src.domain.sheets import (
    SheetPlayer,
    SourceSheet,
    StoredMatch,
    check_sheet,
    drop_uncollected,
    goals_agree,
)

SEASONS = ("2025", "2026")  # 2022 to 2024 are another delivery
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


@dataclass
class Tally:
    """One competition and season."""

    matches: int = 0
    linked: set[int] = field(default_factory=set)  # stored API-Football players
    new: set[int] = field(default_factory=set)
    doubtful: set[int] = field(default_factory=set)
    statistics: int = 0
    goal_mismatches: int = 0  # left as the source has them
    quarantined: Counter = field(default_factory=Counter)


@dataclass(frozen=True)
class SheetReport:
    tallies: dict[tuple[str, str], Tally]  # by competition and season
    links: int  # stored players linked in this run
    created: int
    reviews: int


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
    """One match of the source, judged."""

    params: dict[str, int | str]
    response: list[Any]
    fixture: _Fixture | None = None
    sheet: SourceSheet | None = None
    teams: dict[str, int] = field(default_factory=dict)  # source team to ours
    error: InvalidFixture | None = None
    competition: str = ""
    payload_id: UUID | None = None

    @property
    def accepted(self) -> bool:
        return self.error is None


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
    fixture = found.fixture
    if fixture is None:
        raise InvalidFixture("DQ_FIXTURE_MATCH", "the match is not stored")
    home = found.teams.get(sheet.home)
    away = found.teams.get(sheet.away)
    if (home, away) != (fixture.home_id, fixture.away_id):
        raise InvalidFixture("DQ_TEAM", "the teams differ from the stored match")
    check_sheet(sheet, fixture.result)
    found.sheet = sheet


def _eleven_matches(
    connection: Connection, footy: FootyData, fixtures: Mapping[int, _Fixture]
) -> list[_Match]:
    rows = {
        row["match_id"]: (code, str(season), row)
        for (code, season), found in footy.matches.items()
        if str(season) in SEASONS
        for row in found
    }
    ids = [str(i) for i in footy.sheets if i in rows]
    stored = known_ids(connection, "fixture", ELEVEN_FOOTY, ids)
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
        players = [
            p | {"name": footy.names[footy.merges.get(p["player_id"], p["player_id"])]}
            for p in footy.sheets[match_id]
        ]
        found = _Match(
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
        try:
            _judge(found, _eleven_sheet(match_id, row, players, footy.merges))
        except InvalidFixture as error:
            found.error = error
        matches.append(found)
    return matches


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


class _Bronze:
    """One payload per match, stored only when its content changed."""

    def __init__(self, connection: Connection, observed_at: datetime) -> None:
        self._connection = connection
        self._observed_at = observed_at
        bound: Any = _SameTransaction(connection)
        self.raw = PostgresRawPayloadStore(bound)
        self.run_id: UUID | None = None
        self.stored = 0

    def start(self) -> UUID:
        if self.run_id is None:
            self.run_id = self.raw.start_run(ELEVEN_FOOTY, _COMMAND)
        return self.run_id

    def save(self, matches: Sequence[_Match]) -> None:
        latest = self._latest()
        changed = []
        for match in matches:
            content = canonical_json(match.response).encode()
            stored = latest.get(canonical_json(match.params), (None,))[0]
            if stored != hashlib.sha256(content).hexdigest():
                changed.append(match)
        if changed:
            self.raw.save_all(
                self.start(),
                [
                    RawPayload(
                        ELEVEN_FOOTY,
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
            self.stored = len(changed)
            latest = self._latest()
        for match in matches:
            match.payload_id = latest[canonical_json(match.params)][1]

    def _latest(self) -> dict[str, tuple[str, UUID]]:
        found = self._connection.execute(
            text(
                "SELECT DISTINCT ON (canonical_params) canonical_params, sha256, "
                "payload_id FROM bronze.raw_payloads "
                "WHERE provider = :provider AND endpoint = :endpoint "
                "ORDER BY canonical_params, observed_at DESC"
            ),
            {"provider": ELEVEN_FOOTY, "endpoint": ENDPOINT},
        )
        return {
            canonical_json(params): (sha256, payload_id)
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
        ids = known_ids(connection, "player", ELEVEN_FOOTY, externals)
        stored = set(
            connection.execute(
                text(
                    "SELECT e.external_id, n.name FROM silver.player_external_ids e "
                    "JOIN silver.player_names n USING (player_id) "
                    "WHERE e.provider = :provider"
                ),
                {"provider": ELEVEN_FOOTY},
            ).tuples()
        )
        # A name already on record is left as it was: a repeat changes nothing.
        new = {k: v for k, v in sightings.items() if k not in stored}
        if not new:
            return ids, 0
        added, created = self._publish_names(
            connection, "player", ELEVEN_FOOTY, observed_at, new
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
            version = f"{ELEVEN_FOOTY}-{kind.value}-1"
            if records and (match.payload_id, version) not in published:
                self._publish_snapshot(
                    connection,
                    ELEVEN_FOOTY,
                    version,
                    payload,
                    kind,
                    None,
                    fixture.fixture_id,
                    records,
                )
                added.add(kind)
        return added

    def quarantine(self, connection: Connection, matches: Sequence[_Match]) -> None:
        version = f"{ELEVEN_FOOTY}-sheets-1"
        # What an earlier payload of the match left is judged by the new one.
        connection.execute(
            text(
                "UPDATE bronze.quarantine q SET resolved_at = clock_timestamp() "
                "FROM bronze.raw_payloads p WHERE p.payload_id = q.payload_id "
                "AND q.resolved_at IS NULL AND q.parser_version = :version "
                "AND p.canonical_params->>'fixture' = ANY(:fixtures) "
                "AND q.payload_id <> ALL(:payloads)"
            ),
            {
                "version": version,
                "fixtures": [str(m.params["fixture"]) for m in matches],
                "payloads": [m.payload_id for m in matches],
            },
        )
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
            self._quarantine(connection, version, payload, rejected)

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
        self, connection: Connection, added: set[tuple[int, SnapshotKind]]
    ) -> None:
        for season_id, kind in sorted(added):
            self._publish_coverage(connection, ELEVEN_FOOTY, season_id, kind)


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
    matches: Sequence[_Match], ids: Mapping[str, int]
) -> dict[int, tuple[str, UUID]]:
    """Player to the name and payload of a sheet that lists them."""
    found: dict[int, tuple[str, UUID]] = {}
    for match in matches:
        if match.sheet and match.payload_id:
            for player in match.sheet.players:
                found.setdefault(
                    ids[player.external_id],
                    (normalise_name(player.name), match.payload_id),
                )
    return found


def _doubts(
    connection: Connection,
    decisions: Sequence[Decision],
    matches: Sequence[_Match],
    ids: Mapping[str, int],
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
            other = ids.get(str(candidate))
            if other in seen and other not in api and other != decision.player_id:
                pairs.append((decision.player_id, other, *seen[other]))
    return _open_reviews(connection, pairs)


def _tally(
    connection: Connection,
    matches: Sequence[_Match],
    ids: Mapping[str, int],
    leagues: Mapping[str, int],
) -> dict[tuple[str, str], Tally]:
    """From the sheets and the stored state, so a repeat reports the same."""
    api = set(
        connection.execute(
            text(
                "SELECT player_id FROM silver.player_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": API_FOOTBALL},
        ).scalars()
    )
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
    found: dict[tuple[str, str], Tally] = defaultdict(Tally)
    for match in matches:
        league = leagues.get(match.competition, 0)
        competition = names.get(league, match.competition)
        tally = found[competition, str(match.params["season"])]
        if match.error:
            tally.quarantined[match.error.rule_id] += 1
            continue
        assert match.sheet
        tally.matches += 1
        tally.goal_mismatches += goals_agree(match.sheet) is False
        for player in match.sheet.players:
            if player.appeared:
                tally.statistics += len(player.stats)
            player_id = ids[player.external_id]
            if player_id in api:
                tally.linked.add(player_id)
            else:
                tally.new.add(player_id)
                if player_id in reviewed:
                    tally.doubtful.add(player_id)
    return dict(sorted(found.items()))


def import_sheets(
    engine: Engine,
    footy: FootyData,
    leagues: Mapping[str, int],
    decide: Callable[[Connection], Sequence[Decision]],
    observed_at: datetime,
    *,
    apply: bool,
) -> SheetReport:
    """Without apply everything is done and then rolled back.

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
        added: set[tuple[int, SnapshotKind]] = set()

        fixtures = _fixtures(connection)
        decisions = decide(connection)
        links = _link_stored(connection, decisions)
        matches = _eleven_matches(connection, footy, fixtures)
        bronze.save(matches)
        ids, created = store.publish_names(connection, observed_at, matches)
        for match in matches:
            if match.accepted:
                assert match.fixture
                for kind in store.publish_sheet(
                    connection, match, ids, observed_at, published
                ):
                    added.add((match.fixture.season_id, kind))

        _show_full_names(connection, footy, observed_at)
        store.quarantine(connection, matches)
        reviews = _doubts(connection, decisions, matches, ids)
        store.flush(connection)
        store.coverage(connection, added)
        if bronze.run_id is not None:
            store.quality(connection, bronze.run_id, matches)
            bronze.raw.finish_run(bronze.run_id, RunState.SUCCEEDED, 0, bronze.stored)
        report = SheetReport(
            _tally(connection, matches, ids, leagues),
            links,
            created,
            reviews,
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
        # The stored player keeps only what API-Football said.
        moving = [ELEVEN_FOOTY]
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
        params |= {"new": new, "rank": priority_rank(ELEVEN_FOOTY)}
        for statement in (
            # The names only the lower sources gave leave with them.
            "UPDATE silver.player_names SET player_id = :new "
            "WHERE player_id = :id AND name_rank <> 0",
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
