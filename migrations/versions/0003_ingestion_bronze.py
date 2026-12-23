from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA bronze")
    op.execute("""
        CREATE TABLE metadata.ingestion_runs (
            run_id uuid PRIMARY KEY,
            provider text NOT NULL,
            command text NOT NULL,
            state text NOT NULL CHECK (state IN (
                'running', 'succeeded', 'stopped', 'failed'
            )),
            started_at timestamptz NOT NULL,
            finished_at timestamptz,
            request_count integer NOT NULL DEFAULT 0 CHECK (request_count >= 0),
            stored_count integer NOT NULL DEFAULT 0 CHECK (stored_count >= 0),
            error_code text
        )
        """)
    # The unique constraint's index also serves lookups by provider, endpoint
    # and params (its leading columns).
    op.execute("""
        CREATE TABLE bronze.raw_payloads (
            payload_id uuid PRIMARY KEY,
            run_id uuid NOT NULL REFERENCES metadata.ingestion_runs (run_id),
            provider text NOT NULL,
            endpoint text NOT NULL,
            canonical_params jsonb NOT NULL,
            observed_at timestamptz NOT NULL,
            source text NOT NULL CHECK (source IN ('api', 'local_import')),
            sha256 char(64) NOT NULL,
            results integer NOT NULL CHECK (results >= 0),
            payload jsonb NOT NULL,
            CONSTRAINT raw_payloads_content_key
                UNIQUE (provider, endpoint, canonical_params, sha256)
        )
        """)


def downgrade() -> None:
    op.execute("DROP TABLE bronze.raw_payloads")
    op.execute("DROP TABLE metadata.ingestion_runs")
    op.execute("DROP SCHEMA bronze")
