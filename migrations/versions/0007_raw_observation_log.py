from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every observation of a content, including the repeats that add no payload.
    # A late payload needs them to restore the content it interrupted.
    op.execute("""
        CREATE TABLE bronze.raw_observations (
            provider text NOT NULL,
            endpoint text NOT NULL,
            canonical_params jsonb NOT NULL,
            observed_at timestamptz NOT NULL,
            sha256 text NOT NULL,
            run_id uuid NOT NULL REFERENCES metadata.ingestion_runs (run_id),
            PRIMARY KEY (provider, endpoint, canonical_params, observed_at, sha256)
        )
        """)
    # Repeats discarded before this revision left no trace to recover.
    op.execute(
        "INSERT INTO bronze.raw_observations (provider, endpoint, canonical_params, "
        "observed_at, sha256, run_id) SELECT provider, endpoint, canonical_params, "
        "observed_at, sha256, run_id FROM bronze.raw_payloads"
    )


def downgrade() -> None:
    # Payloads, restored ones included, are valid under 0006 and stay. Only the
    # trace of discarded repeats is lost.
    op.execute("DROP TABLE bronze.raw_observations")
