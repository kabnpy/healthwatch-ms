"""retire product pricing_rules and PricingStrategy, add is_manual_pricing, Decimal default_commission_rate

Revision ID: 8a1b2c3d4e5f
Revises: 7e8f9a0b1c2d
Create Date: 2026-12-02 03:22:30.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "8a1b2c3d4e5f"
down_revision = "7e8f9a0b1c2d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "product",
        sa.Column(
            "is_manual_pricing",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.alter_column(
        "product",
        "default_commission_rate",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=5, scale=2),
        existing_nullable=False,
        postgresql_using="ROUND(default_commission_rate::numeric, 2)",
    )
    op.drop_column("product", "pricing_rules")
    op.drop_column("product", "pricing_strategy")
    op.execute("DROP TYPE IF EXISTS pricingstrategy")


def downgrade():
    pricingstrategy = postgresql.ENUM(
        "Percentage", "FixedTiered", "Manual", name="pricingstrategy"
    )
    pricingstrategy.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "product",
        sa.Column(
            "pricing_strategy",
            pricingstrategy,
            nullable=False,
            server_default="Percentage",
        ),
    )
    op.add_column(
        "product",
        sa.Column(
            "pricing_rules",
            sa.JSON(),
            nullable=False,
            server_default="{}",
        ),
    )
    op.alter_column(
        "product",
        "default_commission_rate",
        existing_type=sa.Numeric(precision=5, scale=2),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="default_commission_rate::double precision",
    )
    op.drop_column("product", "is_manual_pricing")
