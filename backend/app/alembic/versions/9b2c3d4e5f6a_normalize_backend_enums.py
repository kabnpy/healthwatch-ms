"""normalize backend enums

Revision ID: 9b2c3d4e5f6a
Revises: 8a1b2c3d4e5f
Create Date: 2026-12-02 03:24:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = "9b2c3d4e5f6a"
down_revision = "8a1b2c3d4e5f"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DROP TYPE IF EXISTS insuranceclass")
    op.execute("UPDATE activity SET type = 'call' WHERE type = 'phone_call'")


def downgrade():
    pass
