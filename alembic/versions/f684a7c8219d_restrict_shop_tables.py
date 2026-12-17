"""Keep ShopPilot tables private when hosted on a PostgREST-enabled database."""

from alembic import op

revision = "f684a7c8219d"
down_revision = "c749a0f04d11"
branch_labels = None
depends_on = None

_SHOP_TABLES = (
    "shops",
    "shop_members",
    "products",
    "suppliers",
    "supplier_prices",
    "inventory_batches",
    "stock_movements",
    "sales",
    "sale_items",
    "expenses",
    "budgets",
    "agent_runs",
    "agent_findings",
    "recommendations",
    "action_plans",
    "action_plan_items",
    "approval_events",
    "simulation_runs",
)


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        for table in _SHOP_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    # Preserve the protection even if the application rolls back to the previous schema.
    pass
