from alembic import op
from sqlalchemy import text

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_GUARDED = (("silver", "live_states"), ("ml", "live_predictions"))


def upgrade() -> None:
    # Rows from before, and writers that say nothing, count as general.
    op.execute("""
        ALTER TABLE metadata.quota_ledger
        ADD COLUMN purpose text NOT NULL DEFAULT 'general'
        CONSTRAINT quota_ledger_purpose_check CHECK (purpose IN ('live', 'general'))
        """)
    op.execute(
        "ALTER TABLE ml.model_versions DROP CONSTRAINT model_versions_phase_check"
    )
    op.execute("""
        ALTER TABLE ml.model_versions ADD CONSTRAINT model_versions_phase_check
        CHECK (phase IN ('pre_match', 'in_play'))
        """)
    op.execute("""
        CREATE TABLE silver.live_states (
            state_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            revision_no integer NOT NULL CHECK (revision_no > 0),
            observed_at timestamptz NOT NULL,
            payload_id uuid NOT NULL REFERENCES bronze.raw_payloads (payload_id),
            status text NOT NULL CHECK (status <> ''),
            elapsed integer CHECK (elapsed >= 0),
            extra integer CHECK (extra >= 0),
            home_goals integer CHECK (home_goals >= 0),
            away_goals integer CHECK (away_goals >= 0),
            home_red_cards integer CHECK (home_red_cards >= 0),
            away_red_cards integer CHECK (away_red_cards >= 0),
            minute_regressed boolean NOT NULL,
            score_corrected boolean NOT NULL,
            UNIQUE (fixture_id, revision_no),
            CHECK ((home_goals IS NULL) = (away_goals IS NULL)),
            CHECK ((home_red_cards IS NULL) = (away_red_cards IS NULL))
        )
        """)
    op.execute("""
        CREATE TABLE silver.live_observations (
            fixture_id bigint NOT NULL,
            observed_at timestamptz NOT NULL,
            revision_no integer NOT NULL,
            PRIMARY KEY (fixture_id, observed_at),
            FOREIGN KEY (fixture_id, revision_no)
                REFERENCES silver.live_states (fixture_id, revision_no)
        )
        """)
    # The current state is what the latest observation saw, however late an
    # older one arrived.
    op.execute("""
        CREATE VIEW silver.current_live_states AS
        SELECT DISTINCT ON (o.fixture_id) s.state_id, o.fixture_id, o.revision_no,
            o.observed_at, s.observed_at AS changed_at, s.payload_id, s.status,
            s.elapsed, s.extra, s.home_goals, s.away_goals, s.home_red_cards,
            s.away_red_cards, s.minute_regressed, s.score_corrected
        FROM silver.live_observations o
        JOIN silver.live_states s USING (fixture_id, revision_no)
        ORDER BY o.fixture_id, o.observed_at DESC
        """)
    # BETWEEN also rejects NaN, which PostgreSQL sorts above every number.
    op.execute("""
        CREATE TABLE ml.live_predictions (
            prediction_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            state_id bigint NOT NULL REFERENCES silver.live_states (state_id),
            version_id text NOT NULL REFERENCES ml.model_versions (version_id),
            p_home double precision CHECK (p_home BETWEEN 0 AND 1),
            p_draw double precision CHECK (p_draw BETWEEN 0 AND 1),
            p_away double precision CHECK (p_away BETWEEN 0 AND 1),
            unavailable_reason text
                CHECK (unavailable_reason ~ '^[a-z][a-z0-9_]{0,63}$'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (state_id, version_id),
            CHECK (num_nulls(p_home, p_draw, p_away) IN (0, 3)),
            CHECK ((p_home IS NULL) = (unavailable_reason IS NOT NULL)),
            CHECK (abs(p_home + p_draw + p_away - 1) < 1e-6)
        )
        """)
    for schema, table in _GUARDED:
        op.execute(f"""
            CREATE FUNCTION {schema}.refuse_{table}_change() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                -- Emptying an empty table loses nothing, and a TRUNCATE ... CASCADE
                -- from silver reaches it before anything is stored.
                IF TG_OP = 'TRUNCATE'
                    AND NOT EXISTS (SELECT 1 FROM {schema}.{table}) THEN
                    RETURN NULL;
                END IF;
                RAISE EXCEPTION '{schema}.{table} is append-only';
            END
            $$
            """)
        op.execute(f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE OR TRUNCATE ON {schema}.{table}
            FOR EACH STATEMENT EXECUTE FUNCTION {schema}.refuse_{table}_change()
            """)
    op.execute("""
        CREATE TABLE metadata.live_changes (
            sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            change_type text NOT NULL
                CHECK (change_type IN ('state', 'prediction')),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
        """)
    op.execute("""
        CREATE TABLE metadata.live_worker (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            heartbeat_at timestamptz NOT NULL,
            state text NOT NULL
                CHECK (state IN ('active', 'paused', 'no_quota', 'stopped')),
            interval_seconds integer CHECK (interval_seconds > 0),
            next_poll_at timestamptz,
            error_code text CHECK (error_code ~ '^[A-Za-z][A-Za-z0-9_]{0,63}$')
        )
        """)


def _any(query: str) -> bool:
    return op.get_bind().execute(text(query)).first() is not None


def downgrade() -> None:
    # What was observed and published cannot be asked for again.
    if _any("SELECT 1 FROM silver.live_states") or _any(
        "SELECT 1 FROM ml.live_predictions"
    ):
        raise RuntimeError(
            "The live tables hold history: export it, drop the append-only "
            "triggers and empty them first"
        )
    if _any("SELECT 1 FROM ml.model_versions WHERE phase = 'in_play'"):
        raise RuntimeError(
            "ml.model_versions holds in_play versions: remove them first"
        )
    op.execute("DROP TABLE metadata.live_worker")
    op.execute("DROP TABLE metadata.live_changes")
    op.execute("DROP TABLE ml.live_predictions")
    op.execute("DROP VIEW silver.current_live_states")
    op.execute("DROP TABLE silver.live_observations")
    op.execute("DROP TABLE silver.live_states")
    for schema, table in _GUARDED:
        op.execute(f"DROP FUNCTION {schema}.refuse_{table}_change()")
    op.execute(
        "ALTER TABLE ml.model_versions DROP CONSTRAINT model_versions_phase_check"
    )
    op.execute("""
        ALTER TABLE ml.model_versions ADD CONSTRAINT model_versions_phase_check
        CHECK (phase = 'pre_match')
        """)
    op.execute("ALTER TABLE metadata.quota_ledger DROP COLUMN purpose")
