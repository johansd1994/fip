from alembic import op
from sqlalchemy import text

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Content may return after a different one, so it is unique per instant only.
    # The index also serves the lookup of the previous observation.
    op.execute(
        "ALTER TABLE bronze.raw_payloads DROP CONSTRAINT raw_payloads_content_key"
    )
    op.execute(
        "ALTER TABLE bronze.raw_payloads ADD CONSTRAINT raw_payloads_observation_key "
        "UNIQUE (provider, endpoint, canonical_params, observed_at, sha256)"
    )


def downgrade() -> None:
    repeated = (
        op.get_bind()
        .execute(
            text(
                "SELECT 1 FROM bronze.raw_payloads "
                "GROUP BY provider, endpoint, canonical_params, sha256 "
                "HAVING count(*) > 1 LIMIT 1"
            )
        )
        .first()
    )
    if repeated:
        raise RuntimeError(
            "Cannot downgrade 0006: bronze.raw_payloads holds repeated content, "
            "which revision 0005 cannot store. Nothing was deleted."
        )
    op.execute(
        "ALTER TABLE bronze.raw_payloads DROP CONSTRAINT raw_payloads_observation_key"
    )
    op.execute(
        "ALTER TABLE bronze.raw_payloads ADD CONSTRAINT raw_payloads_content_key "
        "UNIQUE (provider, endpoint, canonical_params, sha256)"
    )
