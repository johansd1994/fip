from alembic import op
from sqlalchemy import text

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE metadata.jobs (
            job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            job_type text NOT NULL
                CHECK (job_type IN ('refresh_metrics', 'build_features')),
            idempotency_key text NOT NULL UNIQUE
                CHECK (idempotency_key ~ '^[A-Za-z0-9._:-]{8,100}$'),
            state text NOT NULL DEFAULT 'queued'
                CHECK (state IN ('queued', 'running', 'succeeded', 'failed')),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
            lease_token uuid,
            lease_until timestamptz,
            error_code text CHECK (error_code ~ '^[A-Za-z][A-Za-z0-9_]{0,63}$'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            started_at timestamptz,
            finished_at timestamptz,
            CHECK (num_nulls(lease_token, lease_until)
                = CASE WHEN state = 'running' THEN 0 ELSE 2 END),
            CHECK ((finished_at IS NOT NULL) = (state IN ('succeeded', 'failed'))),
            CHECK (state <> 'failed' OR error_code IS NOT NULL),
            CHECK (state <> 'succeeded' OR error_code IS NULL)
        )
        """)
    # Claiming looks only at unfinished jobs, however long the history grows.
    op.execute("""
        CREATE INDEX jobs_pending ON metadata.jobs (created_at, job_id)
        WHERE state IN ('queued', 'running')
        """)


def downgrade() -> None:
    pending = "SELECT 1 FROM metadata.jobs WHERE state IN ('queued', 'running')"
    if op.get_bind().execute(text(pending)).first():
        raise RuntimeError(
            "metadata.jobs holds pending jobs: run the worker with --drain first"
        )
    op.execute("DROP TABLE metadata.jobs")
