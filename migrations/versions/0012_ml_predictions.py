from alembic import op
from sqlalchemy import text

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # BETWEEN also rejects NaN, which PostgreSQL sorts above every number.
    op.execute("""
        CREATE TABLE ml.predictions (
            prediction_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            version_id text NOT NULL REFERENCES ml.model_versions (version_id),
            cutoff_at timestamptz NOT NULL,
            kickoff_at timestamptz NOT NULL,
            p_home double precision NOT NULL CHECK (p_home BETWEEN 0 AND 1),
            p_draw double precision NOT NULL CHECK (p_draw BETWEEN 0 AND 1),
            p_away double precision NOT NULL CHECK (p_away BETWEEN 0 AND 1),
            expected_home double precision CHECK (expected_home BETWEEN 0 AND 100),
            expected_away double precision CHECK (expected_away BETWEEN 0 AND 100),
            rho double precision CHECK (rho BETWEEN -100 AND 100),
            score_matrix jsonb CHECK (jsonb_typeof(score_matrix) = 'array'),
            tail double precision CHECK (tail BETWEEN 0 AND 1),
            warnings text[] NOT NULL,
            block text NOT NULL CHECK (block ~ '^(comparison|test)-[0-9]{4}-[0-9]{2}$'),
            params_sha256 text NOT NULL CHECK (length(params_sha256) = 64),
            from_registered_artifact boolean NOT NULL,
            evaluation_sha256 text NOT NULL CHECK (length(evaluation_sha256) = 64),
            published_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (fixture_id, version_id, cutoff_at),
            CHECK (cutoff_at < kickoff_at),
            CHECK (abs(p_home + p_draw + p_away - 1) < 1e-6),
            CHECK ((expected_home IS NULL) = (expected_away IS NULL)),
            CHECK (num_nulls(rho, score_matrix, tail) IN (0, 3)),
            CHECK (score_matrix IS NULL OR expected_home IS NOT NULL)
        )
        """)
    op.execute("""
        CREATE TRIGGER predictions_append_only
        BEFORE UPDATE OR DELETE ON ml.predictions
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_opening_change()
        """)
    # Emptying an empty table loses nothing, and a TRUNCATE ... CASCADE from
    # silver reaches this table even before anything is published.
    op.execute("""
        CREATE FUNCTION ml.refuse_prediction_truncate() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM ml.predictions) THEN
                RAISE EXCEPTION 'ml.predictions is append-only';
            END IF;
            RETURN NULL;
        END
        $$
        """)
    op.execute("""
        CREATE TRIGGER predictions_no_truncate
        BEFORE TRUNCATE ON ml.predictions
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_prediction_truncate()
        """)


def downgrade() -> None:
    # The files they come from are local and not in Git: never drop them silently.
    if op.get_bind().execute(text("SELECT 1 FROM ml.predictions")).first():
        raise RuntimeError(
            "ml.predictions holds published predictions: export them, drop the "
            "append-only triggers and empty it first"
        )
    op.execute("DROP TABLE ml.predictions")
    op.execute("DROP FUNCTION ml.refuse_prediction_truncate()")
