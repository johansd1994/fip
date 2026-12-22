from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE metadata.quota_ledger (
            request_id uuid PRIMARY KEY,
            provider text NOT NULL,
            account_alias text NOT NULL,
            endpoint text NOT NULL,
            attempted_at timestamptz NOT NULL,
            completed_at timestamptz,
            outcome text NOT NULL DEFAULT 'reserved' CHECK (outcome IN (
                'reserved', 'success', 'http_error', 'auth_error', 'rate_limited',
                'quota_exhausted', 'provider_error', 'contract_error', 'timeout',
                'transport_error'
            )),
            http_status integer,
            daily_remaining integer CHECK (daily_remaining >= 0),
            minute_remaining integer CHECK (minute_remaining >= 0),
            blocked_until timestamptz
        )
        """)
    op.execute(
        "CREATE INDEX quota_ledger_account_attempted_idx "
        "ON metadata.quota_ledger (provider, account_alias, attempted_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE metadata.quota_ledger")
