from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA gold")
    # Derived from the silver views, so it can always be dropped and rebuilt.
    op.execute("""
        CREATE TABLE gold.team_match_metrics (
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            team_id bigint NOT NULL REFERENCES silver.teams (team_id),
            metric_version text NOT NULL,
            is_home boolean NOT NULL,
            goals_for integer NOT NULL CHECK (goals_for >= 0),
            goals_against integer NOT NULL CHECK (goals_against >= 0),
            points integer NOT NULL,
            shots numeric CHECK (shots >= 0),
            xg numeric CHECK (xg >= 0),
            xg_provider text,
            revision_no integer NOT NULL,
            computed_at timestamptz NOT NULL,
            PRIMARY KEY (fixture_id, team_id, metric_version),
            UNIQUE (fixture_id, is_home, metric_version),
            FOREIGN KEY (fixture_id, revision_no)
                REFERENCES silver.fixture_revisions (fixture_id, revision_no),
            CHECK (points = CASE
                WHEN goals_for > goals_against THEN 3
                WHEN goals_for = goals_against THEN 1
                ELSE 0 END),
            CHECK ((xg IS NULL) = (xg_provider IS NULL))
        )
        """)


def downgrade() -> None:
    op.execute("DROP TABLE gold.team_match_metrics")
    op.execute("DROP SCHEMA gold")
