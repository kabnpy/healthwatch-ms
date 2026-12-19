"""Add quotation opportunities, immutable revisions, and placement requests."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e505"
down_revision = "a1b2c3d4e504"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "quotationopportunity",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("opportunity_number", sa.String(length=64), nullable=False, unique=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("accepted_revision_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_quotationopportunity_client_id", "quotationopportunity", ["client_id"])
    op.create_index("ix_quotationopportunity_status", "quotationopportunity", ["status"])

    op.create_table(
        "quotationrevision",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("opportunity_id", sa.Uuid(), sa.ForeignKey("quotationopportunity.id"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("product.id"), nullable=False),
        sa.Column("external_reference", sa.String(length=128), nullable=True),
        sa.Column("evidence_document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("premium_calculation_id", sa.Uuid(), sa.ForeignKey("premiumcalculation.id"), nullable=True),
        sa.Column("sum_insured", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("net_premium", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("taxes_total", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("total_premium", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("is_inclusive_external", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("terms_snapshot", sa.JSON(), nullable=False),
        sa.Column("override_reason", sa.String(length=500), nullable=True),
        sa.Column("superseded_by_revision_id", sa.Uuid(), nullable=True),
        sa.Column("is_accepted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_quotationrevision_opportunity_id", "quotationrevision", ["opportunity_id"])

    op.create_table(
        "placementrequest",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("internal_reference", sa.String(length=64), nullable=False, unique=True),
        sa.Column("entry_path", sa.String(length=32), nullable=False),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=False),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("product.id"), nullable=False),
        sa.Column("quotation_opportunity_id", sa.Uuid(), sa.ForeignKey("quotationopportunity.id"), nullable=True),
        sa.Column("quotation_revision_id", sa.Uuid(), sa.ForeignKey("quotationrevision.id"), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("coverage_start", sa.Date(), nullable=False),
        sa.Column("coverage_end", sa.Date(), nullable=False),
        sa.Column("sum_insured", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("net_premium", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("total_premium", sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column("is_inclusive_external", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("agreed_cover", sa.JSON(), nullable=False),
        sa.Column("client_instruction_recorded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_instruction_note", sa.String(length=500), nullable=True),
        sa.Column("submitted_to_carrier_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("carrier_confirmation_document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("carrier_policy_number", sa.String(length=128), nullable=True),
        sa.Column("confirmed_policy_id", sa.Uuid(), sa.ForeignKey("policy.id"), nullable=True),
        sa.Column("confirmed_term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_placementrequest_client_id", "placementrequest", ["client_id"])
    op.create_index("ix_placementrequest_status", "placementrequest", ["status"])


def downgrade() -> None:
    op.drop_table("placementrequest")
    op.drop_table("quotationrevision")
    op.drop_table("quotationopportunity")
