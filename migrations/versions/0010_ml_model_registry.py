from alembic import op
from sqlalchemy import text

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA ml")
    op.execute("""
        CREATE TABLE ml.model_versions (
            version_id text PRIMARY KEY CHECK (version_id <> ''),
            family text NOT NULL,
            target text NOT NULL CHECK (target = 'result_90'),
            phase text NOT NULL CHECK (phase = 'pre_match'),
            state text NOT NULL
                CHECK (state IN ('candidate', 'champion', 'retired')),
            hyperparameters jsonb NOT NULL
                CHECK (jsonb_typeof(hyperparameters) = 'object'),
            fallback_hyperparameters jsonb NOT NULL
                CHECK (jsonb_typeof(fallback_hyperparameters) = 'object'),
            chosen_by_rule boolean NOT NULL,
            feature_version text NOT NULL,
            schema_sha256 text NOT NULL CHECK (length(schema_sha256) = 64),
            dataset_sha256 text NOT NULL CHECK (length(dataset_sha256) = 64),
            model_source_sha256 text NOT NULL
                CHECK (length(model_source_sha256) = 64),
            evaluation_sha256 text NOT NULL CHECK (length(evaluation_sha256) = 64),
            artifact_path text NOT NULL CHECK (artifact_path <> ''),
            artifact_sha256 text NOT NULL CHECK (length(artifact_sha256) = 64),
            code_revision text NOT NULL,
            mlflow_run_id text,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (family, evaluation_sha256)
        )
        """)
    op.execute("""
        CREATE UNIQUE INDEX model_versions_one_champion
        ON ml.model_versions (target, phase) WHERE state = 'champion'
        """)
    op.execute("""
        CREATE TABLE ml.model_metrics (
            version_id text NOT NULL REFERENCES ml.model_versions (version_id),
            split text NOT NULL,
            segment text NOT NULL,
            metric text NOT NULL,
            value double precision,
            n integer NOT NULL CHECK (n >= 0),
            low double precision,
            high double precision,
            PRIMARY KEY (version_id, split, segment, metric),
            CHECK ((value IS NULL) = (n = 0)),
            CHECK ((low IS NULL) = (high IS NULL))
        )
        """)
    op.execute("""
        CREATE TABLE ml.model_promotions (
            promotion_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            target text NOT NULL,
            phase text NOT NULL,
            previous_version_id text REFERENCES ml.model_versions (version_id),
            version_id text NOT NULL REFERENCES ml.model_versions (version_id),
            kind text NOT NULL CHECK (kind IN ('promotion', 'rollback')),
            reason text NOT NULL CHECK (btrim(reason) <> ''),
            against_rule boolean NOT NULL,
            promoted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CHECK (previous_version_id <> version_id)
        )
        """)
    op.execute("""
        CREATE FUNCTION ml.refuse_history_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'ml.model_promotions is append-only';
        END
        $$
        """)
    op.execute("""
        CREATE TRIGGER model_promotions_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON ml.model_promotions
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_history_change()
        """)


def downgrade() -> None:
    # Who promoted what, and why, cannot be rebuilt: never drop it silently.
    if op.get_bind().execute(text("SELECT 1 FROM ml.model_promotions")).first():
        raise RuntimeError(
            "ml.model_promotions holds history: export it, drop its append-only "
            "trigger and empty it first"
        )
    op.execute("DROP TABLE ml.model_promotions")
    op.execute("DROP FUNCTION ml.refuse_history_change()")
    op.execute("DROP TABLE ml.model_metrics")
    op.execute("DROP TABLE ml.model_versions")
    op.execute("DROP SCHEMA ml")
