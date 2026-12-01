"""Consolidate 4-role RBAC (ADMIN, AGENT, FINANCE, VIEWER)

Revision ID: 7e8f9a0b1c2d
Revises: 6d7e8f9a0b1c
Create Date: 2026-12-01 23:16:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "7e8f9a0b1c2d"
down_revision = "6d7e8f9a0b1c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TYPE userrole_new AS ENUM ('ADMIN', 'AGENT', 'FINANCE', 'VIEWER')"
    )
    op.execute(
        """
        ALTER TABLE "user"
        ALTER COLUMN role TYPE userrole_new
        USING (
            CASE role::text
                WHEN 'UNDERWRITER' THEN 'AGENT'
                WHEN 'OPERATIONS' THEN 'AGENT'
                WHEN 'CASHIER' THEN 'FINANCE'
                ELSE role::text
            END
        )::userrole_new
        """
    )
    op.execute("DROP TYPE userrole")
    op.execute("ALTER TYPE userrole_new RENAME TO userrole")


def downgrade() -> None:
    op.execute(
        "CREATE TYPE userrole_old AS ENUM ('ADMIN', 'UNDERWRITER', 'CASHIER', 'OPERATIONS', 'VIEWER')"
    )
    op.execute(
        """
        ALTER TABLE "user"
        ALTER COLUMN role TYPE userrole_old
        USING (
            CASE role::text
                WHEN 'AGENT' THEN 'UNDERWRITER'
                WHEN 'FINANCE' THEN 'CASHIER'
                ELSE role::text
            END
        )::userrole_old
        """
    )
    op.execute("DROP TYPE userrole")
    op.execute("ALTER TYPE userrole_old RENAME TO userrole")
