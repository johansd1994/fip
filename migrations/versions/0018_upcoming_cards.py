"""ml.upcoming_cards: the card forecast of each match before kickoff, append-only."""

from alembic import op
from sqlalchemy import text

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # An eleven is written and read whole, so it is jsonb rather than a child
    # table. CASE keeps each cast behind its type check.
    op.execute("""
        CREATE FUNCTION ml.valid_card_starters(starters jsonb) RETURNS boolean
        LANGUAGE sql IMMUTABLE AS $$
        SELECT CASE
            WHEN jsonb_typeof(starters) <> 'array' THEN false
            WHEN jsonb_array_length(starters) > 11 THEN false
            ELSE (
                SELECT coalesce(bool_and(CASE
                        WHEN jsonb_typeof(e -> 'player_id') = 'number'
                            AND jsonb_typeof(e -> 'probability') = 'number'
                            AND jsonb_typeof(e -> 'baseline') = 'number'
                        THEN (e ->> 'probability')::numeric BETWEEN 0 AND 1
                            AND (e ->> 'baseline')::numeric BETWEEN 0 AND 1
                        ELSE false
                    END), true)
                    AND count(DISTINCT e -> 'player_id') = count(*)
                FROM jsonb_array_elements(starters) e
            )
        END
        $$
        """)
    # BETWEEN also rejects NaN, which PostgreSQL sorts above every number.
    sides = ",".join(f"""
            {side}_expected double precision NOT NULL
                CHECK ({side}_expected BETWEEN 0 AND 100),
            {side}_mean double precision NOT NULL
                CHECK ({side}_mean BETWEEN 0 AND 100),
            {side}_sheet_fixture_id bigint REFERENCES silver.fixtures (fixture_id),
            {side}_sheet_at timestamptz CHECK ({side}_sheet_at < computed_at),
            {side}_starters jsonb NOT NULL
                CHECK (ml.valid_card_starters({side}_starters)),
            CHECK (({side}_sheet_fixture_id IS NULL) = ({side}_sheet_at IS NULL)),
            CHECK ({side}_sheet_at IS NOT NULL OR {side}_starters = '[]')
        """ for side in ("home", "away"))
    op.execute(f"""
        CREATE TABLE ml.upcoming_cards (
            card_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            fixture_id bigint NOT NULL REFERENCES silver.fixtures (fixture_id),
            forecast_version text NOT NULL CHECK (forecast_version <> ''),
            computed_at timestamptz NOT NULL,
            kickoff_at timestamptz NOT NULL,
            {sides},
            red_rate double precision NOT NULL CHECK (red_rate BETWEEN 0 AND 1),
            trained_matches integer NOT NULL CHECK (trained_matches >= 0),
            trained_through timestamptz CHECK (trained_through < computed_at),
            inputs_sha256 text NOT NULL CHECK (length(inputs_sha256) = 64),
            code_revision text,
            warnings text[] NOT NULL,
            published_at timestamptz NOT NULL,
            UNIQUE (fixture_id, forecast_version, computed_at),
            CHECK (computed_at < kickoff_at),
            CHECK (computed_at <= published_at),
            CONSTRAINT upcoming_cards_published_before_kickoff
                CHECK (published_at < kickoff_at)
        )
        """)
    # The stamp of 0016 only sets published_at; the refusal of 0011 names the table.
    op.execute("""
        CREATE TRIGGER upcoming_cards_published_at
        BEFORE INSERT ON ml.upcoming_cards
        FOR EACH ROW EXECUTE FUNCTION ml.stamp_upcoming_publication()
        """)
    op.execute("""
        CREATE TRIGGER upcoming_cards_append_only
        BEFORE UPDATE OR DELETE ON ml.upcoming_cards
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_opening_change()
        """)
    # As ml.upcoming_predictions: emptying an empty table loses nothing.
    op.execute("""
        CREATE FUNCTION ml.refuse_cards_truncate() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM ml.upcoming_cards) THEN
                RAISE EXCEPTION 'ml.upcoming_cards is append-only';
            END IF;
            RETURN NULL;
        END
        $$
        """)
    op.execute("""
        CREATE TRIGGER upcoming_cards_no_truncate
        BEFORE TRUNCATE ON ml.upcoming_cards
        FOR EACH STATEMENT EXECUTE FUNCTION ml.refuse_cards_truncate()
        """)


def downgrade() -> None:
    # What was forecast before a match cannot be computed again.
    if op.get_bind().execute(text("SELECT 1 FROM ml.upcoming_cards")).first():
        raise RuntimeError(
            "ml.upcoming_cards holds forecasts: export them, drop the append-only "
            "triggers and empty it first"
        )
    op.execute("DROP TABLE ml.upcoming_cards")
    op.execute("DROP FUNCTION ml.refuse_cards_truncate()")
    op.execute("DROP FUNCTION ml.valid_card_starters(jsonb)")
