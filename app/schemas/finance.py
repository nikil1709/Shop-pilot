"""Pydantic v2 schemas for expenses, budgets, finance summary, and dashboard."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.inventory import InventoryBatchResponse, ProductInventoryStatus
from app.schemas.sales import PeriodSalesMetrics, SaleResponse


class ExpenseCreate(BaseModel):
    """Record a shop operating expense."""

    category: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=300)
    amount: Decimal = Field(gt=Decimal("0.00"), max_digits=12, decimal_places=2)
    expense_date: date


class ExpenseResponse(BaseModel):
    """Serialized operating expense."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    category: str
    description: str
    amount: Decimal
    expense_date: date
    idempotency_key: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class BudgetUpsert(BaseModel):
    """Configure active purchasing budget and minimum cash reserve."""

    period_start: date
    period_end: date
    total_budget: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    minimum_cash_reserve: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def validate_dates(self) -> "BudgetUpsert":
        """Ensure budget period end is not before period start."""
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on or after period_start.")
        return self


class BudgetResponse(BaseModel):
    """Serialized active budget with computed spendable procurement budget."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    period_start: date
    period_end: date
    total_budget: Decimal
    minimum_cash_reserve: Decimal
    allocated_amount: Decimal
    spendable_procurement_budget: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class FinanceSummaryResponse(BaseModel):
    """Strict separation of revenue, profit, operating expenses, reserve, and spendable budget."""

    period_start: date
    period_end: date
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    operating_expenses: Decimal
    estimated_net_profit: Decimal
    budget_configured: bool
    total_budget: Decimal
    minimum_cash_reserve: Decimal
    allocated_budget: Decimal
    spendable_procurement_budget: Decimal
    warnings: list[str]


class DashboardInventoryKPIs(BaseModel):
    """Inventory health KPIs for the shop dashboard."""

    active_products_count: int
    low_stock_products_count: int
    expiring_soon_products_count: int
    expired_batches_count: int
    total_inventory_cost_value: Decimal


class DashboardResponse(BaseModel):
    """Unified dashboard payload combining finance, sales, inventory alerts, and action status."""

    as_of_date: date
    finance_summary: FinanceSummaryResponse
    today_sales: PeriodSalesMetrics
    inventory_kpis: DashboardInventoryKPIs
    low_stock_products: list[ProductInventoryStatus]
    expiring_soon_batches: list[InventoryBatchResponse]
    recent_sales: list[SaleResponse]
    pending_action_plans_count: int
