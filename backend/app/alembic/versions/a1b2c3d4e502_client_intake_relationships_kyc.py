"""Add client enquiry fields, party relationships, and KYC evidence checklist."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e502"
down_revision = "a1b2c3d4e501"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("client", "kra_pin", existing_type=sa.String(), nullable=True)
    op.add_column(
        "client",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
    )
    op.add_column(
        "client",
        sa.Column("enquiry_purpose", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "client",
        sa.Column("source_reference", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "client",
        sa.Column("privacy_notice_acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "client",
        sa.Column("privacy_lawful_basis", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_client_source_reference", "client", ["source_reference"])

    op.create_table(
        "clientrelationship",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("related_client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("relationship_role", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_clientrelationship_client_id", "clientrelationship", ["client_id"])
    op.create_index("ix_clientrelationship_related_client_id", "clientrelationship", ["related_client_id"])
    op.create_index("ix_clientrelationship_relationship_role", "clientrelationship", ["relationship_role"])

    op.create_table(
        "kycevidenceitem",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("requirement_code", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("scope", sa.String(length=128), nullable=False, server_default="party"),
        sa.Column("required_for_action", sa.String(length=64), nullable=False, server_default="placement"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="missing"),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("document.id"), nullable=True),
        sa.Column("verified_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
        sa.Column("followup_activity_id", sa.Uuid(), sa.ForeignKey("activity.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_kycevidenceitem_client_id", "kycevidenceitem", ["client_id"])
    op.create_index("ix_kycevidenceitem_requirement_code", "kycevidenceitem", ["requirement_code"])
    op.create_index("ix_kycevidenceitem_status", "kycevidenceitem", ["status"])


def downgrade() -> None:
    op.drop_table("kycevidenceitem")
    op.drop_table("clientrelationship")
    op.drop_index("ix_client_source_reference", table_name="client")
    op.drop_column("client", "privacy_lawful_basis")
    op.drop_column("client", "privacy_notice_acknowledged_at")
    op.drop_column("client", "source_reference")
    op.drop_column("client", "enquiry_purpose")
    op.drop_column("client", "status")
    op.alter_column("client", "kra_pin", existing_type=sa.String(), nullable=False)
