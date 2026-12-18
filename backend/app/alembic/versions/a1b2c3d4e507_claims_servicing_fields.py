"""Add claims servicing fields (term-at-loss, owner, follow-up, insurer decision, closure outcome)."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e507"
down_revision = "a1b2c3d4e506"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("claim", sa.Column("carrier_reference", sa.String(length=128), nullable=True))
    op.add_column("claim", sa.Column("claimant_name", sa.String(length=255), nullable=True))
    op.add_column("claim", sa.Column("affected_subject", sa.String(length=255), nullable=True))
    op.add_column(
        "claim",
        sa.Column("policy_term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=True),
    )
    op.add_column(
        "claim",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.add_column("claim", sa.Column("next_action", sa.String(length=500), nullable=True))
    op.add_column("claim", sa.Column("followup_date", sa.Date(), nullable=True))
    op.add_column("claim", sa.Column("insurer_decision", sa.String(length=255), nullable=True))
    op.add_column("claim", sa.Column("closure_outcome", sa.String(length=255), nullable=True))
    op.create_index("ix_claim_policy_term_id", "claim", ["policy_term_id"])
    op.create_index("ix_claim_owner_id", "claim", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_claim_owner_id", table_name="claim")
    op.drop_index("ix_claim_policy_term_id", table_name="claim")
    op.drop_column("claim", "closure_outcome")
    op.drop_column("claim", "insurer_decision")
    op.drop_column("claim", "followup_date")
    op.drop_column("claim", "next_action")
    op.drop_column("claim", "owner_id")
    op.drop_column("claim", "policy_term_id")
    op.drop_column("claim", "affected_subject")
    op.drop_column("claim", "claimant_name")
    op.drop_column("claim", "carrier_reference")
