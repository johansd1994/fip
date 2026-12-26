"""Calendar and match detail from silver."""

from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Engine, RowMapping, text

from src.adapters.db.query_scope import FIXTURE_ROWS, read_scope
from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Scope
from src.application.queries.fixtures import (
    FixtureFilters,
    FixtureRecord,
    FixtureRow,
    Ref,
    Revision,
    ScorePair,
    Venue,
)

_FILTERS = """
    (CAST(:start AS timestamptz) IS NULL OR r.kickoff_at >= :start)
    AND (CAST(:end AS timestamptz) IS NULL OR r.kickoff_at <= :end)
    AND (CAST(:league_id AS bigint) IS NULL OR s.league_id = :league_id)
    AND (CAST(:season AS text) IS NULL OR s.label = :season)
    AND (CAST(:team_id AS bigint) IS NULL
        OR :team_id IN (f.home_team_id, f.away_team_id))
    AND (CAST(:status AS text) IS NULL OR r.status = :status)
"""

_IDENTITY = """
    f.fixture_id, l.league_id, l.name AS league, s.label AS season,
    h.team_id AS home_id, h.name AS home, a.team_id AS away_id, a.name AS away
"""

_NAMES = """
JOIN silver.leagues l ON l.league_id = s.league_id
JOIN silver.teams h ON h.team_id = f.home_team_id
JOIN silver.teams a ON a.team_id = f.away_team_id
"""

_LIST = f"""
SELECT {_IDENTITY}, r.kickoff_at, r.status, r.round, r.stage,
    r.ft_home, r.ft_away, r.observed_at
FROM {FIXTURE_ROWS} {_NAMES}
WHERE {_FILTERS}
    AND (CAST(:after_kickoff AS timestamptz) IS NULL
        OR (r.kickoff_at, f.fixture_id) > (:after_kickoff, :after_id))
ORDER BY r.kickoff_at, f.fixture_id
LIMIT :limit
"""

# The revision that was current among those stored by then, ordered as the
# silver.current_fixture_revisions view does.
_DETAIL = f"""
SELECT {_IDENTITY}, r.revision_no, r.kickoff_at, r.status, r.round, r.stage,
    r.ft_home, r.ft_away, r.et_home, r.et_away, r.pen_home, r.pen_away,
    r.observed_at, r.available_at, r.provider, v.name AS venue, v.city
FROM silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
{_NAMES}
LEFT JOIN LATERAL (
    SELECT x.*, p.provider FROM silver.fixture_revisions x
    JOIN bronze.raw_payloads p ON p.payload_id = x.payload_id
    WHERE x.fixture_id = f.fixture_id
        AND (CAST(:as_of AS timestamptz) IS NULL OR x.available_at <= :as_of)
    ORDER BY x.observed_at DESC, x.payload_id DESC, x.revision_no DESC
    LIMIT 1
) r ON true
LEFT JOIN silver.venues v ON v.venue_id = r.venue_id
WHERE f.fixture_id = :fixture_id
"""


def _score(row: RowMapping, kind: str) -> ScorePair | None:
    home = row[f"{kind}_home"]
    return None if home is None else ScorePair(home, row[f"{kind}_away"])


def _identity(row: RowMapping) -> tuple[int, Ref, str, Ref, Ref]:
    return (
        row["fixture_id"],
        Ref(row["league_id"], row["league"]),
        row["season"],
        Ref(row["home_id"], row["home"]),
        Ref(row["away_id"], row["away"]),
    )


def _item(row: RowMapping) -> FixtureRow:
    fixture_id, league, season, home, away = _identity(row)
    return FixtureRow(
        fixture_id,
        row["kickoff_at"],
        row["status"],
        row["round"],
        row["stage"],
        league,
        season,
        home,
        away,
        _score(row, "ft"),
        row["observed_at"],
    )


def _revision(row: RowMapping) -> Revision | None:
    if row["revision_no"] is None:
        return None
    return Revision(
        row["revision_no"],
        row["kickoff_at"],
        row["status"],
        row["round"],
        row["stage"],
        None if row["venue"] is None else Venue(row["venue"], row["city"]),
        _score(row, "ft"),
        _score(row, "et"),
        _score(row, "pen"),
        row["observed_at"],
        row["available_at"],
        row["provider"],
    )


class PostgresFixtureQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_fixtures(
        self, filters: FixtureFilters, after: tuple[datetime, int] | None, limit: int
    ) -> tuple[Sequence[FixtureRow], Scope]:
        params = asdict(filters)
        kickoff, fixture_id = after or (None, None)
        keyset = {"after_kickoff": kickoff, "after_id": fixture_id, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_LIST), params | keyset).mappings().all()
            scope = read_scope(connection, _FILTERS, params)
        return [_item(row) for row in found], scope

    def fixture(self, fixture_id: int, as_of: datetime | None) -> FixtureRecord | None:
        params = {"fixture_id": fixture_id, "as_of": as_of}
        with snapshot(self._engine) as connection:
            row = connection.execute(text(_DETAIL), params).mappings().first()
        if row is None:
            return None
        return FixtureRecord(*_identity(row), _revision(row))
