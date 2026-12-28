"""Link settlement and commission transactions to their endorsement."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e510"
down_revision = "a1b2c3d4e509"


def upgrade() -> None:
    for table in ("premiumobligation", "commissionentitlement"):
        op.add_column(
            table,
            sa.Column(
                "endorsement_id",
                sa.Uuid(),
                sa.ForeignKey("termendorsement.risk_note_id"),
            ),
        )


def downgrade() -> None:
    for table in ("commissionentitlement", "premiumobligation"):
        op.drop_column(table, "endorsement_id")
