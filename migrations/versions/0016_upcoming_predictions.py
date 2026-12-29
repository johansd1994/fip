"""ml.upcoming_predictions: what was predicted before each kickoff, append-only."""

from alembic import op
from sqlalchemy import text

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # BETWEEN also rejects NaN, which PostgreSQL sorts above every number.
    op.execute("""
        CREATE TABLE ml.upcoming_predictions (
            prediction_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            version_id text NOT NULL REFERENCES ml.model_versions (version_id),
            computed_at timestamptz NOT NULL,
            kickoff_at timestamptz NOT NULL,
            p_home double precision NOT NULL CHECK (p_home BETWEEN 0 AND 1),
            p_draw double precision NOT NULL CHECK (p_draw BETWEEN 0 AND 1),
            p_away double precision NOT NULL CHECK (p_away BETWEEN 0 AND 1),
            base_home double precision NOT NULL CHECK (base_home BETWEEN 0 AND 1),
            base_draw double precision NOT NULL CHECK (base_draw BETWEEN 0 AND 1),
            base_away double precision NOT NULL CHECK (base_away BETWEEN 0 AND 1),
            expected_home double precision CHECK (expected_home BETWEEN 0 AND 100),
            expected_away double precision CHECK (expected_away BETWEEN 0 AND 100),
            rho double precision CHECK (rho BETWEEN -100 AND 100),
            score_matrix jsonb CHECK (jsonb_typeof(score_matrix) = 'array'),
            tail double precision CHECK (tail BETWEEN 0 AND 1),
            trained_through timestamptz,
            trained_matches integer NOT NULL CHECK (trained_matches >= 0),
            inputs_sha256 text NOT NULL CHECK (length(inputs_sha256) = 64),
            code_revision text,
            warnings text[] NOT NULL,
            published_at timestamptz NOT NULL,
            UNIQUE (fixture_id, version_id, computed_at),
            CHECK (computed_at < kickoff_at),
            CHECK (computed_at <= published_at),
            CONSTRAINT upcoming_published_before_kickoff
                CHECK (published_at < kickoff_at),
            CHECK (trained_through < computed_at),
            CHECK (abs(p_home + p_draw + p_away - 1) < 1e-6),
            CHECK (abs(base_home + base_draw + base_away - 1) < 1e-6),
            CHECK ((expected_home IS NULL) = (expected_away IS NULL)),
            CHECK (num_nulls(rho, score_matrix, tail) IN (0, 3)),
            CHECK (score_matrix IS NULL OR expected_home IS NOT NULL)
        )
        """)
    # A trigger, not a default: a caller cannot choose when it was published.
    op.execute("""
        CREATE FUNCTION ml.stamp_upcoming_publication() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.published_at := clock_timestamp();
            RETURN NEW;
        END
        $$
        """)
    op.execute("""
        CREATE TRIGGER upcoming_predictions_published_at
        BEFORE INSERT ON ml.upcoming_predictions
        FOR EACH ROW EXECUTE FUNCTION ml.stamp_upcoming_publication()
        """)
    op.execute("""
        CREATE TRIGGER upcoming_predictions_append_only
        BEFORE UPDATE OR DELETE ON ml.upcoming_predictions
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_opening_change()
        """)
    # As ml.predictions: emptying an empty table loses nothing.
    op.execute("""
        CREATE FUNCTION ml.refuse_upcoming_truncate() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM ml.upcoming_predictions) THEN
                RAISE EXCEPTION 'ml.upcoming_predictions is append-only';
            END IF;
            RETURN NULL;
        END
        $$
        """)
    op.execute("""
        CREATE TRIGGER upcoming_predictions_no_truncate
        BEFORE TRUNCATE ON ml.upcoming_predictions
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_upcoming_truncate()
        """)


def downgrade() -> None:
    # What was predicted before a match cannot be computed again.
    if op.get_bind().execute(text("SELECT 1 FROM ml.upcoming_predictions")).first():
        raise RuntimeError(
            "ml.upcoming_predictions holds predictions: export them, drop the "
            "append-only triggers and empty it first"
        )
    op.execute("DROP TABLE ml.upcoming_predictions")
    op.execute("DROP FUNCTION ml.refuse_upcoming_truncate()")
    op.execute("DROP FUNCTION ml.stamp_upcoming_publication()")
