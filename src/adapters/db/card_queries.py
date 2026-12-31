"""What the card forecast reads: team sheets of 2022/23 and 2023/24, nothing else."""

from datetime import UTC
from typing import Any

from sqlalchemy import Connection, text

# The season guard: later seasons never reach the code (docs/ml/03-cards.md).
SEASONS = ("2022", "2023")

_FIXTURES = """
SELECT f.fixture_id, f.home_team_id, f.away_team_id, l.name AS league,
    x.external_id AS competition, s.label AS season
FROM silver.fixtures f
JOIN silver.seasons s USING (season_id)
JOIN silver.leagues l ON l.league_id = s.league_id
JOIN silver.league_external_ids x
    ON x.league_id = s.league_id AND x.provider = :provider
WHERE s.label = ANY(:seasons)
"""
_REVISIONS = f"""
SELECT o.*, r.kickoff_at, r.status, r.ft_home, r.ft_away,
    r.available_at, r.payload_id, r.revision_no
FROM ({_FIXTURES}) o
JOIN silver.fixture_revisions r USING (fixture_id)
ORDER BY o.fixture_id, r.available_at, r.payload_id, r.revision_no
"""
_CURRENT = f"""
SELECT o.*, r.kickoff_at, r.stage
FROM ({_FIXTURES}) o
JOIN silver.current_fixture_revisions r USING (fixture_id)
ORDER BY r.kickoff_at, o.fixture_id
"""
_IDS = f"SELECT fixture_id FROM ({_FIXTURES}) o"
_SHEETS = f"""
WITH statistics AS (
    SELECT fixture_id, team_id, player_id,
        max(value) FILTER (WHERE stat_code = 'games.minutes') AS minutes,
        max(value) FILTER (WHERE stat_code = 'cards.yellow') AS yellow,
        max(value) FILTER (WHERE stat_code = 'cards.red') AS red
    FROM silver.preferred_player_statistics
    WHERE fixture_id IN ({_IDS})
    GROUP BY fixture_id, team_id, player_id
)
SELECT l.fixture_id, l.team_id, l.player_id, l.is_starter, l.position,
    s.minutes, s.yellow, s.red
FROM silver.preferred_fixture_lineups l
LEFT JOIN statistics s USING (fixture_id, team_id, player_id)
WHERE l.fixture_id IN ({_IDS})
ORDER BY l.fixture_id, l.team_id, l.player_id
"""


def read_card_rows(
    connection: Connection, provider: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Revisions, current fixtures and sheet rows of the allowed seasons."""
    params = {"provider": provider, "seasons": list(SEASONS)}
    revisions, current, sheets = (
        [_utc(r) for r in connection.execute(text(query), params).mappings()]
        for query in (_REVISIONS, _CURRENT, _SHEETS)
    )
    return revisions, current, sheets


def _utc(row: Any) -> dict[str, Any]:
    return {
        k: v.astimezone(UTC) if k in ("kickoff_at", "available_at") else v
        for k, v in row.items()
    }
