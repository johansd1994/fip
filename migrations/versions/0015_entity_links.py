from alembic import op
from sqlalchemy import text

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_NAMES = ("team_names", "player_names")


def upgrade() -> None:
    # entity_id points to the table named by entity_type, so it carries no FK.
    op.execute("""
        CREATE TABLE metadata.entity_links (
            provider text NOT NULL,
            entity_type text NOT NULL CHECK (entity_type IN (
                'league', 'team', 'venue', 'fixture', 'player'
            )),
            external_id text NOT NULL,
            entity_id bigint NOT NULL,
            method text NOT NULL CHECK (method <> ''),
            evidence jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (provider, entity_type, external_id)
        )
        """)
    op.execute("""
        CREATE TABLE metadata.source_discrepancies (
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            provider text NOT NULL,
            payload_id uuid NOT NULL REFERENCES bronze.raw_payloads (payload_id),
            field text NOT NULL
                CHECK (field IN ('status', 'score_90', 'kickoff_at')),
            stored_value text,
            incoming_value text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (fixture_id, provider, payload_id, field)
        )
        """)
    # The priority of the provider that said the name (0 is the highest): it
    # decides the display name of an entity known to several.
    for table in _NAMES:
        op.execute(
            f"ALTER TABLE silver.{table} "
            "ADD COLUMN name_rank smallint NOT NULL DEFAULT 0"
        )


def downgrade() -> None:
    for table in ("entity_links", "source_discrepancies"):
        query = text(f"SELECT 1 FROM metadata.{table}")
        if op.get_bind().execute(query).first() is not None:
            raise RuntimeError(
                f"metadata.{table} holds history: export it and empty it first"
            )
    for table in _NAMES:
        op.execute(f"ALTER TABLE silver.{table} DROP COLUMN name_rank")
    op.execute("DROP TABLE metadata.source_discrepancies")
    op.execute("DROP TABLE metadata.entity_links")
