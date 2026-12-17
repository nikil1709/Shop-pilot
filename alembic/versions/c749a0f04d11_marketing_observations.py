"""Store shop-scoped marketing observations."""

import sqlalchemy as sa
from alembic import op

revision = "c749a0f04d11"
down_revision = "e7acb4f05823"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "marketing_observations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "shop_id", sa.Uuid(), sa.ForeignKey("shops.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("measurement", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_marketing_observations_shop_id", "marketing_observations", ["shop_id"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE marketing_observations ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_index("ix_marketing_observations_shop_id", table_name="marketing_observations")
    op.drop_table("marketing_observations")
