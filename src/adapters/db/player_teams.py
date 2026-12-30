"""Which teams players were seen with: the preferred sheets and statistics of
each match, and the injury reports.

It reads the player's rows first and then keeps those of the preferred provider,
like the silver.preferred_* views: through the views the planner does not use
the player index and each of these queries takes hundreds of milliseconds.
"""

from sqlalchemy import Connection, text

from src.application.queries.fixtures import Ref
from src.application.queries.player_teams import SeenWith

# Rows of the players in :players. MATERIALIZED keeps the planner from expanding
# the views row by row.
CHOSEN = """
    SELECT c.content_snapshot_id AS snapshot_id, c.provider
    FROM silver.current_snapshots c
    JOIN silver.preferred_fixture_detail p USING (fixture_id, provider)
    WHERE c.kind IN ('lineups', 'players')
"""

SEEN = f"""
WITH chosen AS MATERIALIZED ({CHOSEN}), sheets AS MATERIALIZED (
    SELECT player_id, team_id, fixture_id, snapshot_id
    FROM silver.fixture_lineups WHERE player_id = ANY(:players)
), statistics AS MATERIALIZED (
    SELECT player_id, team_id, fixture_id, snapshot_id,
        max(value) FILTER (WHERE stat_code = 'games.minutes') AS minutes
    FROM silver.player_statistics WHERE player_id = ANY(:players)
    GROUP BY player_id, team_id, fixture_id, snapshot_id
), seen AS (
    SELECT player_id, team_id, fixture_id, true AS sheet, false AS played,
        NULL::numeric AS minutes, provider
    FROM sheets JOIN chosen USING (snapshot_id)
    UNION ALL
    SELECT player_id, team_id, fixture_id, false, true, minutes, provider
    FROM statistics JOIN chosen USING (snapshot_id)
    UNION ALL
    SELECT player_id, team_id, fixture_id, false, false, NULL, provider
    FROM silver.current_injury_observations WHERE player_id = ANY(:players)
)
"""

_SEEN_WITH = f"""{SEEN}
SELECT x.player_id, x.team_id, t.name, s.label,
    max(ARRAY[extract(epoch FROM r.kickoff_at), x.fixture_id])
        FILTER (WHERE x.sheet) AS last_sheet,
    max(r.kickoff_at) FILTER (WHERE x.sheet) AS last_sheet_at,
    array_agg(x.fixture_id) FILTER (WHERE x.played) AS played,
    sum(x.minutes) AS minutes
FROM seen x
JOIN silver.fixtures f ON f.fixture_id = x.fixture_id
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.current_fixture_revisions r ON r.fixture_id = x.fixture_id
JOIN silver.teams t ON t.team_id = x.team_id
GROUP BY x.player_id, x.team_id, t.name, s.label
"""


def seen_with(
    connection: Connection, players: list[int]
) -> dict[int, tuple[SeenWith, ...]]:
    found: dict[int, list[SeenWith]] = {}
    for row in connection.execute(text(_SEEN_WITH), {"players": players}):
        sheet = row.last_sheet
        found.setdefault(row.player_id, []).append(
            SeenWith(
                Ref(row.team_id, row.name),
                row.label,
                None if sheet is None else (row.last_sheet_at, int(sheet[1])),
                frozenset(row.played or ()),
                None if row.minutes is None else float(row.minutes),
            )
        )
    return {player: tuple(rows) for player, rows in found.items()}
