"""Pydantic v2 schemas for sales creation, reversals, and summaries."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SaleItemInput(BaseModel):
    """Requested line item in a sale."""

    product_id: uuid.UUID
    quantity: int = Field(gt=0)


class SaleCreate(BaseModel):
    """Create a point-of-sale transaction."""

    items: list[SaleItemInput] = Field(min_length=1)
    payment_method: str = Field(default="cash", min_length=1, max_length=32)
    notes: str | None = Field(default=None, max_length=500)


class SaleItemResponse(BaseModel):
    """Serialized batch-allocated sale line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    batch_id: uuid.UUID | None
    quantity: int
    unit_selling_price: Decimal
    unit_cost_price: Decimal
    line_revenue: Decimal
    line_cogs: Decimal


class SaleResponse(BaseModel):
    """Serialized sale transaction with line items."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    sale_number: str
    status: str
    payment_method: str
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    idempotency_key: str | None
    notes: str | None
    created_by: uuid.UUID | None
    reversed_at: datetime | None
    reversed_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    items: list[SaleItemResponse]


class SaleReverseRequest(BaseModel):
    """Optional reason when reversing a completed sale."""

    reason: str | None = Field(default=None, max_length=300)


class PeriodSalesMetrics(BaseModel):
    """Aggregated completed sales metrics for a date range."""

    period_start: date
    period_end: date
    sale_count: int
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal


class SalesSummaryResponse(BaseModel):
    """Daily and monthly sales summary for a shop."""

    as_of_date: date
    daily: PeriodSalesMetrics
    monthly: PeriodSalesMetrics
