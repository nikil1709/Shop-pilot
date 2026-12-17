"""ORM model registry exporting Base and all 18 core ShopPilot entities."""

from app.core.database import Base
from app.models.ai import (
    ActionPlan,
    ActionPlanItem,
    AgentFinding,
    AgentRun,
    ApprovalEvent,
    Recommendation,
    SimulationRun,
)
from app.models.catalog import Product, Supplier, SupplierPrice
from app.models.finance import Budget, Expense
from app.models.inventory import InventoryBatch, StockMovement
from app.models.marketing import MarketingObservation
from app.models.sales import Sale, SaleItem
from app.models.shop import Shop, ShopMember

__all__ = [
    "ActionPlan",
    "ActionPlanItem",
    "AgentFinding",
    "AgentRun",
    "ApprovalEvent",
    "Base",
    "Budget",
    "Expense",
    "InventoryBatch",
    "MarketingObservation",
    "Product",
    "Recommendation",
    "Sale",
    "SaleItem",
    "Shop",
    "ShopMember",
    "SimulationRun",
    "StockMovement",
    "Supplier",
    "SupplierPrice",
]
