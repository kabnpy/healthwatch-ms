"""Add direct insurer premium settlement and monthly commission reconciliation tables."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e506"
down_revision = "a1b2c3d4e505"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "premiumobligation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("policy_id", sa.Uuid(), sa.ForeignKey("policy.id"), nullable=True),
        sa.Column("policy_term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=True),
        sa.Column("payer_name", sa.String(length=255), nullable=True),
        sa.Column("transaction_type", sa.String(length=64), nullable=False, server_default="new_business"),
        sa.Column("reference_number", sa.String(length=64), nullable=False, unique=True),
        sa.Column("authorized_debit_note_number", sa.String(length=64), nullable=True),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="KES"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "directsettlementreceipt",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("payer_name", sa.String(length=255), nullable=True),
        sa.Column("recipient_type", sa.String(length=32), nullable=False, server_default="insurer"),
        sa.Column("reference", sa.String(length=128), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="KES"),
        sa.Column("agency_cash_impact", sa.Numeric(precision=15, scale=2), nullable=False, server_default="0.00"),
        sa.Column("evidence_document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("verified_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "directsettlementallocation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("directsettlementreceipt.id"), nullable=False),
        sa.Column("obligation_id", sa.Uuid(), sa.ForeignKey("premiumobligation.id"), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("allocation_date", sa.Date(), nullable=False),
        sa.Column("recorded_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "directsettlementreversal",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("directsettlementreceipt.id"), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "premiumadjustment",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("obligation_id", sa.Uuid(), sa.ForeignKey("premiumobligation.id"), nullable=False),
        sa.Column("adjustment_type", sa.String(length=32), nullable=False),
        sa.Column("document_number", sa.String(length=64), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "commissionentitlement",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("policy_id", sa.Uuid(), sa.ForeignKey("policy.id"), nullable=False),
        sa.Column("policy_term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("product.id"), nullable=True),
        sa.Column("calculation_base", sa.String(length=64), nullable=False, server_default="net_premium"),
        sa.Column("rate_percent", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("earning_condition", sa.String(length=64), nullable=False, server_default="on_settlement"),
        sa.Column("expected_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("earned_amount", sa.Numeric(precision=15, scale=2), nullable=False, server_default="0.00"),
        sa.Column("withholding_tax", sa.Numeric(precision=15, scale=2), nullable=False, server_default="0.00"),
        sa.Column("other_deductions", sa.Numeric(precision=15, scale=2), nullable=False, server_default="0.00"),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("earned_date", sa.Date(), nullable=True),
        sa.Column("source_settlement_id", sa.Uuid(), sa.ForeignKey("directsettlementreceipt.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "commissionreceipt",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("reference", sa.String(length=128), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("amount_received", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("statement_document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("recorded_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "commissionallocation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("commissionreceipt.id"), nullable=False),
        sa.Column("entitlement_id", sa.Uuid(), sa.ForeignKey("commissionentitlement.id"), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("allocation_date", sa.Date(), nullable=False),
        sa.Column("recorded_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )

    op.create_table(
        "commissionadjustment",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("entitlement_id", sa.Uuid(), sa.ForeignKey("commissionentitlement.id"), nullable=False),
        sa.Column("adjustment_type", sa.String(length=32), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("commissionadjustment")
    op.drop_table("commissionallocation")
    op.drop_table("commissionreceipt")
    op.drop_table("commissionentitlement")
    op.drop_table("premiumadjustment")
    op.drop_table("directsettlementreversal")
    op.drop_table("directsettlementallocation")
    op.drop_table("directsettlementreceipt")
    op.drop_table("premiumobligation")
