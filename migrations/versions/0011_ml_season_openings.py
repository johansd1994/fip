from alembic import op
from sqlalchemy import text

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

_TABLES = ("season_openings", "season_opening_results")


def upgrade() -> None:
    op.execute("""
        CREATE TABLE ml.season_openings (
            opening_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            season text NOT NULL CHECK (season ~ '^[0-9]{4}$'),
            reason text NOT NULL CHECK (btrim(reason) <> ''),
            repeat_reason text CHECK (btrim(repeat_reason) <> ''),
            code_revision text NOT NULL CHECK (code_revision <> ''),
            setup_sha256 text NOT NULL CHECK (length(setup_sha256) = 64),
            champion_version_id text NOT NULL
                REFERENCES ml.model_versions (version_id),
            opened_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
        """)
    # The outcome of a finished run is another row: openings are never updated.
    op.execute("""
        CREATE TABLE ml.season_opening_results (
            opening_id bigint PRIMARY KEY
                REFERENCES ml.season_openings (opening_id),
            content_sha256 text NOT NULL CHECK (length(content_sha256) = 64),
            completed_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
        """)
    op.execute("""
        CREATE FUNCTION ml.refuse_opening_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'ml.% is append-only', TG_TABLE_NAME;
        END
        $$
        """)
    for table in _TABLES:
        op.execute(f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE OR TRUNCATE ON ml.{table}
            FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_opening_change()
            """)


def downgrade() -> None:
    # That a season was seen, and why, cannot be rebuilt: never drop it silently.
    if op.get_bind().execute(text("SELECT 1 FROM ml.season_openings")).first():
        raise RuntimeError(
            "ml.season_openings holds openings: export them, drop the append-only "
            "triggers and empty both tables first"
        )
    op.execute("DROP TABLE ml.season_opening_results")
    op.execute("DROP TABLE ml.season_openings")
    op.execute("DROP FUNCTION ml.refuse_opening_change()")
