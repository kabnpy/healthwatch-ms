"""Add authoritative PolicyTerm table and Policy container continuity fields."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e503"
down_revision = "a1b2c3d4e502"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product",
        sa.Column(
            "default_renewable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "policy",
        sa.Column("internal_reference", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "policy",
        sa.Column(
            "predecessor_policy_id",
            sa.Uuid(),
            sa.ForeignKey("policy.id"),
            nullable=True,
        ),
    )
    op.add_column(
        "policy",
        sa.Column("is_renewable", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "policy",
        sa.Column("policy_number_history", sa.JSON(), nullable=True),
    )
    op.create_index("ix_policy_internal_reference", "policy", ["internal_reference"], unique=True)
    op.create_index("ix_policy_predecessor_policy_id", "policy", ["predecessor_policy_id"])

    op.create_table(
        "policyterm",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("policy_id", sa.Uuid(), sa.ForeignKey("policy.id"), nullable=False),
        sa.Column("term_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="confirmed"),
        sa.Column("coverage_start", sa.Date(), nullable=False),
        sa.Column("coverage_end", sa.Date(), nullable=False),
        sa.Column("sum_insured", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("net_premium", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("total_premium", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("agreed_cover", sa.JSON(), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False, server_default="placement"),
        sa.Column("source_reference", sa.String(length=128), nullable=True),
        sa.Column("risk_note_id", sa.Uuid(), sa.ForeignKey("risknote.id"), nullable=True),
        sa.Column("evidence_document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("cancelled_at", sa.Date(), nullable=True),
        sa.Column("cancellation_reason", sa.String(length=500), nullable=True),
        sa.Column("cancellation_authority", sa.String(length=255), nullable=True),
        sa.Column("cancellation_scope", sa.String(length=128), nullable=True),
        sa.Column("reinstated_from", sa.Date(), nullable=True),
        sa.Column("reinstatement_evidence_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("predecessor_term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_policyterm_policy_id", "policyterm", ["policy_id"])
    op.create_index("ix_policyterm_status", "policyterm", ["status"])
    op.create_index("ix_policyterm_coverage_start", "policyterm", ["coverage_start"])
    op.create_index("ix_policyterm_coverage_end", "policyterm", ["coverage_end"])
    op.create_index("ix_policyterm_source_reference", "policyterm", ["source_reference"])


def downgrade() -> None:
    op.drop_table("policyterm")
    op.drop_index("ix_policy_predecessor_policy_id", table_name="policy")
    op.drop_index("ix_policy_internal_reference", table_name="policy")
    op.drop_column("policy", "policy_number_history")
    op.drop_column("policy", "is_renewable")
    op.drop_column("policy", "predecessor_policy_id")
    op.drop_column("policy", "internal_reference")
    op.drop_column("product", "default_renewable")
