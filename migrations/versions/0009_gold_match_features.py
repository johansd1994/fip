from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Append-only: a snapshot is added when the input changes, never rewritten.
    op.execute("""
        CREATE TABLE gold.match_features (
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            feature_version text NOT NULL,
            snapshot_no integer NOT NULL CHECK (snapshot_no >= 1),
            cutoff timestamptz NOT NULL,
            input_hash text NOT NULL CHECK (length(input_hash) = 64),
            "values" jsonb NOT NULL CHECK (jsonb_typeof("values") = 'object'),
            computed_at timestamptz NOT NULL,
            PRIMARY KEY (fixture_id, feature_version, snapshot_no)
        )
        """)
    op.execute("""
        CREATE VIEW gold.current_match_features AS
        SELECT DISTINCT ON (fixture_id, feature_version) * FROM gold.match_features
        ORDER BY fixture_id, feature_version, snapshot_no DESC
        """)


def downgrade() -> None:
    op.execute("DROP VIEW gold.current_match_features")
    op.execute("DROP TABLE gold.match_features")
