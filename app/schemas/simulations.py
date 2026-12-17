"""Pydantic v2 schemas for the non-mutating Business Decision Lab simulator."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.agents import ProcurementOptimizationResult


class SupplierPriceOverride(BaseModel):
    """Temporary supplier unit-cost override for a what-if simulation."""

    product_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    unit_cost: Decimal = Field(gt=Decimal("0.00"), max_digits=12, decimal_places=2)


class SimulationCreateRequest(BaseModel):
    """Scenario simulation inputs (all overrides are strictly non-mutating)."""

    name: str = Field(default="What-If Scenario", min_length=1, max_length=160)
    total_budget: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    minimum_cash_reserve: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    product_priorities: dict[uuid.UUID, float] = Field(default_factory=dict)
    supplier_price_overrides: list[SupplierPriceOverride] = Field(default_factory=list)
    demand_multiplier: Decimal = Field(
        default=Decimal("1.00"),
        ge=Decimal("0.10"),
        le=Decimal("5.00"),
    )
    demand_overrides: dict[uuid.UUID, Decimal] = Field(default_factory=dict)
    discount_percentages: dict[uuid.UUID, Decimal] = Field(default_factory=dict)
    horizon_days: int = Field(default=14, ge=1, le=90)


class SpendingComparison(BaseModel):
    """Baseline vs. simulated procurement spend and remaining budget comparison."""

    baseline_spend: Decimal
    simulated_spend: Decimal
    spend_delta: Decimal
    baseline_remaining_budget: Decimal
    simulated_remaining_budget: Decimal
    simulated_remaining_total_cash: Decimal


class SimulationProductProjection(BaseModel):
    """Per-product stock coverage and stockout risk under simulated parameters."""

    product_id: uuid.UUID
    product_name: str
    current_stock: int
    recommended_purchase_qty: int
    projected_post_order_stock: int
    simulated_daily_demand: float
    estimated_stock_coverage_days: float | None
    stockout_risk: Literal["high", "medium", "low"]
    effective_selling_price: Decimal
    applied_discount_pct: Decimal


class SimulationResponse(BaseModel):
    """Full output of a non-mutating Business Decision Lab simulation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    name: str
    baseline_plan: ProcurementOptimizationResult
    simulated_plan: ProcurementOptimizationResult
    spending_comparison: SpendingComparison
    product_projections: list[SimulationProductProjection]
    stockout_risks: list[str]
    assumptions: list[str]
    created_at: datetime
