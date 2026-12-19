"""Preserve endorsement history and insurer commission confirmations."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e509"
down_revision = "a1b2c3d4e508"


def upgrade() -> None:
    op.add_column(
        "commissionentitlement",
        sa.Column("confirmation_document_id", sa.Uuid(), sa.ForeignKey("document.id")),
    )
    op.create_unique_constraint(
        "uq_commission_confirmation_document",
        "commissionentitlement",
        ["confirmation_document_id"],
    )
    op.add_column(
        "commissionentitlement", sa.Column("confirmation_reference", sa.String(128))
    )
    op.add_column(
        "commissionentitlement",
        sa.Column("confirmed_by_id", sa.Uuid(), sa.ForeignKey("user.id")),
    )
    op.add_column(
        "commissionentitlement", sa.Column("confirmed_at", sa.DateTime(timezone=True))
    )
    op.create_table(
        "termendorsement",
        sa.Column(
            "risk_note_id", sa.Uuid(), sa.ForeignKey("risknote.id"), primary_key=True
        ),
        sa.Column("term_id", sa.Uuid(), sa.ForeignKey("policyterm.id"), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cover", sa.JSON(), nullable=False),
        sa.Column("net_delta", sa.Numeric(15, 2), nullable=False),
        sa.Column("total_delta", sa.Numeric(15, 2), nullable=False),
    )
    op.create_index("ix_termendorsement_term_id", "termendorsement", ["term_id"])


def downgrade() -> None:
    op.drop_table("termendorsement")
    for column in (
        "confirmation_document_id",
        "confirmation_reference",
        "confirmed_by_id",
        "confirmed_at",
    ):
        op.drop_column("commissionentitlement", column)
