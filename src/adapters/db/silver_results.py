"""Results of a source without ids: they only finish fixtures that exist."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, text

from src.adapters.db.silver_common import known_ids
from src.adapters.db.silver_links import Discrepancy, record_discrepancies
from src.adapters.db.silver_matching import writable
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.open_matchday import ResultRow
from src.application.ports import RejectedRow, RowParserPort, StoredPayload
from src.domain.fixtures import InvalidFixture, Score, Stage
from src.domain.providers import API_FOOTBALL, OPEN_MATCHDAY, Observation, differences

# Stages whose 90-minute score is the final one: the source adds extra time in.
PUBLISHED = frozenset(
    {Stage.REGULAR_SEASON.value, Stage.GROUP.value, Stage.LEAGUE_PHASE.value}
)
# A decision of a higher source that a played score does not undo.
HELD = frozenset({"AWD", "CANC", "ABD", "WO"})
_SAME_DAY = timedelta(days=3)
# Further than this from the stored date, a row without a time is a move.
_UNTIMED = timedelta(days=1)
# Within this the stored kickoff is right: the source's time convention is rough.
_SAME_KICKOFF = timedelta(hours=2)


def team_key(league: int, name: str) -> str:
    """The external id of a team: the source has names only, one per competition."""
    return f"{league}:{name}"


def season_fixtures(
    connection: Connection, league: int, season: str
) -> list[dict[str, Any]]:
    """The stored matches of a league season as they read now."""
    found = connection.execute(
        text(
            "SELECT f.fixture_id, f.home_team_id, f.away_team_id, r.kickoff_at, "
            "r.status, r.round, r.stage, r.venue_id, r.ft_home, r.ft_away "
            "FROM silver.league_external_ids l "
            "JOIN silver.seasons s USING (league_id) "
            "JOIN silver.fixtures f USING (season_id) "
            "JOIN silver.current_fixture_revisions r USING (fixture_id) "
            "WHERE l.provider = :provider AND l.external_id = :league "
            "AND s.label = :season"
        ),
        {"provider": API_FOOTBALL, "league": str(league), "season": season},
    )
    return [dict(row) for row in found.mappings()]


@dataclass(frozen=True)
class Resolved:
    """Which stored match each row is."""

    matched: list[tuple[dict[str, Any], list[ResultRow]]]  # fixture, its rows
    rejected: dict[int, InvalidFixture]  # by row index


def only_fixture(
    candidates: Sequence[dict[str, Any]], day: date
) -> dict[str, Any] | None:
    """The stored match of a row, out of those between its two teams."""
    near = [f for f in candidates if abs(f["kickoff_at"].date() - day) <= _SAME_DAY]
    if not near:  # a league season crosses a pair once, on whatever date
        near = [f for f in candidates if f["stage"] == Stage.REGULAR_SEASON]
    return near[0] if len(near) == 1 else None


def resolve(
    connection: Connection,
    league: int,
    season: str,
    rows: Sequence[ResultRow],
    observed_at: datetime,
) -> Resolved:
    """observed_at: the download time, which no result can come before."""
    keys = [team_key(league, name) for r in rows for name in (r.home, r.away)]
    teams = known_ids(connection, "team", OPEN_MATCHDAY, keys)
    stored = season_fixtures(connection, league, season)
    pairs = defaultdict(list)
    for fixture in stored:
        pairs[fixture["home_team_id"], fixture["away_team_id"]].append(fixture)
    rejected: dict[int, InvalidFixture] = {}
    found: dict[int, list[ResultRow]] = defaultdict(list)
    for row in rows:
        if _starts_after(observed_at, row.kickoff_at, row.day):
            rejected[row.index] = _not_started()
            continue
        home = teams.get(team_key(league, row.home))
        away = teams.get(team_key(league, row.away))
        if home is None or away is None:
            rejected[row.index] = InvalidFixture(
                "DQ_TEAM_MATCH", "team name is not linked"
            )
            continue
        fixture = only_fixture(pairs.get((home, away), []), row.day)
        if fixture is None:
            rejected[row.index] = InvalidFixture(
                "DQ_FIXTURE_MATCH", "not exactly one stored fixture"
            )
            continue
        found[fixture["fixture_id"]].append(row)
    matched = []
    for fixture in stored:
        same = found.get(fixture["fixture_id"])
        if not same:
            continue
        error = _doubt(fixture, same, observed_at)
        if error:
            rejected |= {row.index: error for row in same}
            continue
        # Nothing may depend on the order of the file.
        same.sort(key=lambda r: (r.day, r.kickoff_at or datetime.max, r.home, r.away))
        matched.append((fixture, same))
    return Resolved(matched, rejected)


def _starts_after(instant: datetime, kickoff: datetime | None, day: date) -> bool:
    if kickoff is None:
        return day > instant.astimezone(UTC).date()
    return kickoff > instant


def _not_started() -> InvalidFixture:
    return InvalidFixture("DQ_NOT_STARTED", "kickoff is after the download")


def _doubt(
    fixture: dict[str, Any], rows: Sequence[ResultRow], observed_at: datetime
) -> InvalidFixture | None:
    """Why the rows of one match cannot finish it."""
    if len({r.score for r in rows}) > 1:
        return InvalidFixture(
            "DQ_SCORE_CONFLICT", "rows of one match disagree on the score"
        )
    stored = fixture["kickoff_at"]
    day = stored.astimezone(UTC).date()
    if all(r.kickoff_at is None and abs(r.day - day) > _UNTIMED for r in rows):
        return InvalidFixture("DQ_MOVED_NO_TIME", "moved match without a time")
    # The stored time wins over a close one, and it may still be ahead.
    if _kickoff(stored, rows) > observed_at:
        return _not_started()
    return None


def _kickoff(stored: datetime, rows: Sequence[ResultRow]) -> datetime:
    """The stored one, unless every time the source gives says the match moved."""
    given = [r.kickoff_at for r in rows if r.kickoff_at is not None]
    if not given or any(abs(at - stored) <= _SAME_KICKOFF for at in given):
        return stored
    return min(given)


@dataclass(frozen=True)
class _Finished:
    external_id: str
    season_label: str
    kickoff_at: datetime
    regulation: Score
    status: str = "FT"


class PostgresResultStore(PostgresSilverStore):
    def _write(
        self,
        connection: Connection,
        provider: str,
        parser: RowParserPort,
        payload: StoredPayload,
        batch: Any,  # a ResultBatch: the parser that reaches this store makes one
    ) -> tuple[int, int, int, Sequence[RejectedRow]]:
        season = str(payload.params["season"])
        resolved = resolve(
            connection,
            payload.params["league"],
            season,
            batch.rows,
            payload.observed_at,
        )
        incoming: list[_Finished] = []
        stored: dict[str, dict[str, Any]] = {}
        held: list[Discrepancy] = []
        for fixture, rows in resolved.matched:
            if fixture["stage"] not in PUBLISHED:
                continue
            key = str(fixture["fixture_id"])
            kickoff = _kickoff(fixture["kickoff_at"], rows)
            made = _Finished(key, season, kickoff, rows[0].score)
            if fixture["status"] in HELD:
                held += self._held(fixture, made, provider)
                continue
            incoming.append(made)
            stored[key] = fixture
        ids = {key: fixture["fixture_id"] for key, fixture in stored.items()}
        written, discrepancies = writable(connection, provider, payload, incoming, ids)
        contents = {
            ids[f.external_id]: {
                "kickoff_at": f.kickoff_at,
                "status": f.status,
                "round": stored[f.external_id]["round"],
                "stage": stored[f.external_id]["stage"],
                "venue_id": stored[f.external_id]["venue_id"],
                "ft_home": f.regulation.home,
                "ft_away": f.regulation.away,
                "et_home": None,
                "et_away": None,
                "pen_home": None,
                "pen_away": None,
            }
            for f in written
        }
        added = self._append_revisions(connection, payload, contents)
        record_discrepancies(
            connection, provider, payload.payload_id, [*discrepancies, *held]
        )
        rejected = (
            *batch.rejected,
            *(
                RejectedRow(index, error.rule_id, error.reason)
                for index, error in resolved.rejected.items()
            ),
        )
        return 0, added, 0, rejected

    def _held(
        self, fixture: dict[str, Any], made: _Finished, provider: str
    ) -> list[Discrepancy]:
        standing = Observation(
            API_FOOTBALL,
            fixture["status"],
            fixture["kickoff_at"],
            Score(fixture["ft_home"], fixture["ft_away"]),
        )
        incoming = Observation(provider, made.status, made.kickoff_at, made.regulation)
        return [
            (fixture["fixture_id"], *difference)
            for difference in differences(standing, incoming)
        ]
