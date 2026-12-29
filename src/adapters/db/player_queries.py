"""Player search from silver."""

from collections.abc import Sequence

from sqlalchemy import Engine, text

from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.application.queries.common import Key, Scope
from src.application.queries.fixtures import Ref
from src.application.queries.players import PlayerRow

# The stored keys are normalise_name of every name a player has had, so searching
# them means exactly what it means for teams. position() rather than LIKE, so
# that % and _ are ordinary characters.
_FOUND = """
    SELECT o.player_id FROM silver.player_names o
    WHERE position(:search IN o.normalized_name) > 0
"""

# Events are left out: every match with events has lineups, and the team of an
# own goal is not necessarily the team of its player.
_SOURCES = (
    "silver.preferred_player_statistics",
    "silver.preferred_fixture_lineups",
    "silver.current_injury_observations",
)


def _seen(where: str) -> str:
    return " UNION ".join(
        f"SELECT player_id, team_id, fixture_id FROM {source} WHERE {where}"
        for source in _SOURCES
    )


# The matches of the players found, which is what freshness and source describe.
_SCOPE = f"""
    f.fixture_id IN (SELECT x.fixture_id FROM ({_seen(
        f"CAST(:search AS text) IS NULL OR player_id IN ({_FOUND})"
    )}) x)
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

_TEAMS = f"""
SELECT DISTINCT s.player_id, t.team_id, t.name
FROM ({_seen("player_id = ANY(:players)")}) s
JOIN silver.teams t ON t.team_id = s.team_id
ORDER BY s.player_id, t.name, t.team_id
"""

_MATCHES = """
SELECT player_id, count(DISTINCT fixture_id)
FROM silver.preferred_player_statistics
WHERE player_id = ANY(:players)
GROUP BY player_id
"""


class PostgresPlayerQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_players(
        self, search: str | None, after: Key | None, limit: int
    ) -> tuple[Sequence[PlayerRow], Scope]:
        params = {"search": search}
        name, player_id = after or (None, None)
        keyset = {"after_name": name, "after_id": player_id, "limit": limit}
        with snapshot(self._engine) as connection:
            found = connection.execute(text(_PLAYERS), params | keyset).all()
            players = {"players": [row.player_id for row in found]}
            teams: dict[int, list[Ref]] = {}
            for player, team, team_name in connection.execute(text(_TEAMS), players):
                teams.setdefault(player, []).append(Ref(team, team_name))
            matches = dict(connection.execute(text(_MATCHES), players).tuples().all())
            scope = read_scope(connection, _SCOPE, params)
        rows = [
            PlayerRow(
                row.player_id,
                row.name,
                row.sort_key,
                tuple(teams.get(row.player_id, ())),
                matches.get(row.player_id, 0),
            )
            for row in found
        ]
        return rows, scope
