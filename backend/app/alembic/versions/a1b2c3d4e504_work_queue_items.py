"""Add shared operational work queue table."""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e504"
down_revision = "a1b2c3d4e503"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workqueueitem",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("client.id"), nullable=False),
        sa.Column("policy_id", sa.Uuid(), sa.ForeignKey("policy.id"), nullable=True),
        sa.Column("insurer_id", sa.Uuid(), sa.ForeignKey("insurer.id"), nullable=True),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("product.id"), nullable=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("next_action", sa.String(length=500), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("source_entity_type", sa.String(length=64), nullable=True),
        sa.Column("source_entity_id", sa.Uuid(), nullable=True),
        sa.Column("reassignment_history", sa.JSON(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by_id", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_workqueueitem_category", "workqueueitem", ["category"])
    op.create_index("ix_workqueueitem_status", "workqueueitem", ["status"])
    op.create_index("ix_workqueueitem_client_id", "workqueueitem", ["client_id"])
    op.create_index("ix_workqueueitem_owner_id", "workqueueitem", ["owner_id"])
    op.create_index("ix_workqueueitem_due_date", "workqueueitem", ["due_date"])


def downgrade() -> None:
    op.drop_table("workqueueitem")
