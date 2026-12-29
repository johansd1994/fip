"""One provider's sheets and player statistics per match."""

from alembic import op
from sqlalchemy import text

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

_VIEWS = {
    "preferred_fixture_lineups": "fixture_lineups",
    "preferred_player_statistics": "player_statistics",
}
_INDEXES = {
    "fixture_lineups": ("player_id", "fixture_id"),
    "player_statistics": ("player_id", "fixture_id"),
}


def upgrade() -> None:
    # A provider with player statistics goes first: a sheet alone must not hide
    # them. Then the order of src/domain/providers.py, stand-in included.
    op.execute("""
        CREATE VIEW silver.preferred_fixture_detail AS
        SELECT DISTINCT ON (fixture_id) fixture_id, provider
        FROM silver.current_snapshots
        WHERE kind IN ('lineups', 'players')
        ORDER BY fixture_id, kind = 'players' DESC, CASE provider
            WHEN 'api_football' THEN 0 WHEN 'synthetic_replay' THEN 0
            WHEN 'eleven_footy' THEN 1 ELSE 2 END, provider
        """)
    # OFFSET 0 keeps the planner from flattening the snapshots into the join:
    # flattened, it cannot reach a player's rows through their index.
    for view, table in _VIEWS.items():
        op.execute(f"""
            CREATE VIEW silver.{view} AS
            SELECT r.*, c.provider, c.payload_id, c.observed_at, c.available_at
            FROM silver.{table} r
            JOIN (
                SELECT s.content_snapshot_id, s.provider, s.payload_id,
                    s.observed_at, s.available_at
                FROM silver.current_snapshots s
                JOIN silver.preferred_fixture_detail p
                    USING (fixture_id, provider)
                WHERE s.kind IN ('lineups', 'players')
                OFFSET 0
            ) c ON r.snapshot_id = c.content_snapshot_id
            """)
    for table, columns in _INDEXES.items():
        for column in columns:
            op.execute(
                f"CREATE INDEX {table}_{column}_idx ON silver.{table} ({column})"
            )


def downgrade() -> None:
    imported = text(
        "SELECT 1 FROM silver.snapshots "
        "WHERE provider IN ('eleven_footy', 'open_matchday') LIMIT 1"
    )
    if op.get_bind().execute(imported).first() is not None:
        raise RuntimeError(
            "silver.snapshots holds imported detail, which revision 0016 would "
            "count twice. Nothing was dropped."
        )
    for table, columns in _INDEXES.items():
        for column in columns:
            op.execute(f"DROP INDEX silver.{table}_{column}_idx")
    for view in (*_VIEWS, "preferred_fixture_detail"):
        op.execute(f"DROP VIEW silver.{view}")
