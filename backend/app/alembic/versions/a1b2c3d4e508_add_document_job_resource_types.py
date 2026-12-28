"""Add quotation, credit_note, and settlement_confirmation to documentjobresourcetype enum."""

from alembic import op

revision = "a1b2c3d4e508"
down_revision = "a1b2c3d4e507"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE documentjobresourcetype ADD VALUE IF NOT EXISTS 'QUOTATION'"
        )
        op.execute(
            "ALTER TYPE documentjobresourcetype ADD VALUE IF NOT EXISTS 'CREDIT_NOTE'"
        )
        op.execute(
            "ALTER TYPE documentjobresourcetype ADD VALUE IF NOT EXISTS 'SETTLEMENT_CONFIRMATION'"
        )


def downgrade() -> None:
    # PostgreSQL enum value removal is not directly supported without recreating the type.
    pass
