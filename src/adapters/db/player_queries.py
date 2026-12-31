"""Player search from silver."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Engine, text

from src.adapters.db.player_teams import chosen, seen_with
from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Key, Scope
from src.application.queries.players import PlayerRow
from src.domain.providers import ELEVEN_FOOTY, OPEN_MATCHDAY

# The stored keys are normalise_name of every name a player has had, so searching
# them means exactly what it means for teams. position() rather than LIKE, so
# that % and _ are ordinary characters.
_FOUND = """
    SELECT o.player_id FROM silver.player_names o
    WHERE position(:search IN o.normalized_name) > 0
"""

# The matches behind the answer, which is what freshness and source describe:
# those of the players found, or every one with a sheet, statistics or report.
# Events are left out: every match with events has lineups.
_EVERYONE = """
    f.fixture_id IN (
        SELECT fixture_id FROM silver.snapshots
        WHERE kind IN ('lineups', 'players')
        UNION SELECT fixture_id FROM silver.current_injury_observations)
"""

# Only which matches, for thousands of players at once: their sheets, plus
# statistics. An imported source publishes each player with statistics on its
# sheet too, so only the others' statistics are read. The players are a hashed
# subquery: ANY(array) would search the list again for every row.
_AMONG = "player_id IN (SELECT unnest(CAST(:players AS bigint[])))"

_OF_THE_FOUND = f"""
    f.fixture_id IN (
        WITH chosen AS MATERIALIZED ({chosen()})
        SELECT l.fixture_id
        FROM silver.fixture_lineups l JOIN chosen USING (snapshot_id)
        WHERE l.{_AMONG}
        UNION SELECT fixture_id FROM silver.player_statistics
        WHERE {_AMONG} AND snapshot_id = ANY(ARRAY(
            SELECT snapshot_id FROM chosen WHERE kind = 'players'
                AND provider NOT IN ('{ELEVEN_FOOTY}', '{OPEN_MATCHDAY}')))
        UNION SELECT fixture_id FROM silver.current_injury_observations
        WHERE {_AMONG})
"""

_PLAYERS = f"""
SELECT p.player_id, p.name, n.normalized_name AS sort_key
FROM silver.players p
JOIN silver.player_names n ON n.player_id = p.player_id AND n.name = p.name
WHERE (CAST(:search AS text) IS NULL OR p.player_id IN ({_FOUND}))
    AND (CAST(:after_name AS text) IS NULL
        OR (n.normalized_name COLLATE "C", p.player_id) > (:after_name, :after_id))
ORDER BY n.normalized_name COLLATE "C", p.player_id
LIMIT :limit
"""


class PostgresPlayerQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_players(
        self, search: str | None, after: Key | None, limit: int
    ) -> tuple[Sequence[PlayerRow], Scope]:
        params: dict[str, Any] = {"search": search}
        name, player_id = after or (None, None)
        keyset = {"after_name": name, "after_id": player_id, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_PLAYERS), params | keyset).all()
            seen = seen_with(connection, [row.player_id for row in found])
            if search is None:
                scope = read_scope(connection, _EVERYONE, {})
            else:
                everyone = list(connection.execute(text(_FOUND), params).scalars())
                scope = read_scope(connection, _OF_THE_FOUND, {"players": everyone})
        rows = [
            PlayerRow(
                row.player_id, row.name, row.sort_key, seen.get(row.player_id, ())
            )
            for row in found
        ]
        return rows, scope
