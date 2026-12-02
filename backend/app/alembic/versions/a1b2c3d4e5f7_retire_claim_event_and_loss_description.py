"""retire ClaimEvent and Claim.loss_description, add Activity.claim_id

Revision ID: a1b2c3d4e5f7
Revises: 9b2c3d4e5f6a
Create Date: 2026-12-02 03:25:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f7"
down_revision = "9b2c3d4e5f6a"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_table("claimevent")
    op.execute("DROP TYPE IF EXISTS claimeventtype")
    op.drop_column("claim", "loss_description")
    op.add_column("activity", sa.Column("claim_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(None, "activity", "claim", ["claim_id"], ["id"])


def downgrade():
    pass
