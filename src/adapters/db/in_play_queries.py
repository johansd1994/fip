"""What the in-play validation reads: the stored pre-match forecasts of 2023/24."""

from typing import Any

from sqlalchemy import Connection, text

# The season guard: no caller chooses another one (docs/ml/04-in-play.md).
SEASON = "2023"

# The latest cutoff of each match; the champion row of that same cutoff.
_ROWS = """
SELECT DISTINCT ON (p.fixture_id) p.fixture_id, s.label AS season,
    l.name AS league, x.external_id AS match_id, r.ft_home, r.ft_away,
    p.expected_home, p.expected_away,
    p.p_home AS m3_home, p.p_draw AS m3_draw, p.p_away AS m3_away,
    c.p_home AS champion_home, c.p_draw AS champion_draw,
    c.p_away AS champion_away
FROM ml.predictions p
JOIN silver.fixtures f USING (fixture_id)
JOIN silver.seasons s USING (season_id)
JOIN silver.leagues l ON l.league_id = s.league_id
JOIN silver.current_fixture_revisions r USING (fixture_id)
LEFT JOIN silver.fixture_external_ids x
    ON x.fixture_id = p.fixture_id AND x.provider = 'eleven_footy'
LEFT JOIN ml.predictions c
    ON c.fixture_id = p.fixture_id AND c.version_id = :champion
    AND c.cutoff_at = p.cutoff_at
WHERE p.version_id = :goals AND s.label = :season AND p.block LIKE 'comparison-%'
ORDER BY p.fixture_id, p.cutoff_at DESC, x.external_id
"""


def read_forecasts(
    connection: Connection, goals: str, champion: str
) -> list[dict[str, Any]]:
    params = {"goals": goals, "champion": champion, "season": SEASON}
    return [dict(r) for r in connection.execute(text(_ROWS), params).mappings()]
