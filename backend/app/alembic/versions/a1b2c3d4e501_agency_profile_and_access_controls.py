"""Add agency profile configuration, security audit log, and sensitive access flags."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e501"
down_revision = "84ad575ef310"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column(
            "can_access_kyc",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "user",
        sa.Column(
            "can_access_medical",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    op.create_table(
        "agencyprofile",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("singleton_key", sa.String(length=32), nullable=False, unique=True),
        sa.Column("agency_name", sa.String(length=255), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("tagline", sa.String(length=255), nullable=True),
        sa.Column("physical_address", sa.String(length=500), nullable=True),
        sa.Column("postal_address", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("accounts_email", sa.String(length=255), nullable=True),
        sa.Column("operations_email", sa.String(length=255), nullable=True),
        sa.Column("kra_pin", sa.String(length=64), nullable=True),
        sa.Column("ira_registration", sa.String(length=128), nullable=True),
        sa.Column("mpesa_paybill", sa.String(length=64), nullable=True),
        sa.Column("bank_name", sa.String(length=128), nullable=True),
        sa.Column("bank_branch", sa.String(length=128), nullable=True),
        sa.Column("bank_account_name", sa.String(length=255), nullable=True),
        sa.Column("bank_account_number", sa.String(length=64), nullable=True),
        sa.Column("bank_swift_code", sa.String(length=32), nullable=True),
        sa.Column(
            "risk_note_prefix", sa.String(length=16), nullable=False, server_default="RN"
        ),
        sa.Column(
            "invoice_prefix", sa.String(length=16), nullable=False, server_default="INV"
        ),
        sa.Column(
            "credit_note_prefix", sa.String(length=16), nullable=False, server_default="CN"
        ),
        sa.Column(
            "quotation_prefix", sa.String(length=16), nullable=False, server_default="QT"
        ),
        sa.Column(
            "claim_prefix", sa.String(length=16), nullable=False, server_default="CLM"
        ),
        sa.Column(
            "receipt_prefix", sa.String(length=16), nullable=False, server_default="RCP"
        ),
        sa.Column(
            "default_reminder_days", sa.Integer(), nullable=False, server_default="30"
        ),
        sa.Column("expiry_horizon_days", sa.JSON(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="KES"),
        sa.Column(
            "business_timezone",
            sa.String(length=64),
            nullable=False,
            server_default="Africa/Nairobi",
        ),
        sa.Column("updated_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_agencyprofile_singleton_key", "agencyprofile", ["singleton_key"])

    op.create_table(
        "securityauditlog",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=True),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_securityauditlog_event_type", "securityauditlog", ["event_type"])
    op.create_index("ix_securityauditlog_actor_id", "securityauditlog", ["actor_id"])
    op.create_index("ix_securityauditlog_target_type", "securityauditlog", ["target_type"])
    op.create_index("ix_securityauditlog_target_id", "securityauditlog", ["target_id"])
    op.create_index("ix_securityauditlog_created_at", "securityauditlog", ["created_at"])


def downgrade() -> None:
    op.drop_table("securityauditlog")
    op.drop_table("agencyprofile")
    op.drop_column("user", "can_access_medical")
    op.drop_column("user", "can_access_kyc")
