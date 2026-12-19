"""Keep the evidence and terms relied upon at each renewal decision."""

import sqlalchemy as sa
from alembic import op

revision = "84ad575ef310"
down_revision = "97556ff01177"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "renewaldecision",
        sa.Column(
            "renewal_id", sa.Uuid(), sa.ForeignKey("renewal.id"), primary_key=True
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user.id")),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("document.id")),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("renewaldecision")
