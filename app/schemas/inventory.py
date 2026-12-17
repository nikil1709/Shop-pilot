"""Pydantic v2 schemas for inventory batches, stock movements, and inventory views."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MovementType = Literal["purchase_in", "sale_out", "sale_reversal_in", "adjustment", "wastage"]


class InventoryBatchCreate(BaseModel):
    """Receive a new inventory batch."""

    product_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    batch_code: str = Field(min_length=1, max_length=64)
    received_quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    expiry_date: date | None = None
    received_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class InventoryBatchResponse(BaseModel):
    """Serialized inventory batch."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    product_id: uuid.UUID
    supplier_id: uuid.UUID | None
    batch_code: str
    received_quantity: int
    remaining_quantity: int
    unit_cost: Decimal
    expiry_date: date | None
    received_at: datetime
    is_expired: bool = False
    created_at: datetime
    updated_at: datetime


class StockMovementCreate(BaseModel):
    """Record a manual stock movement (adjustment, wastage, or receipt onto batch)."""

    product_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    movement_type: Literal["adjustment", "wastage"]
    quantity_delta: int
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_movement_sign(self) -> "StockMovementCreate":
        """Ensure quantity_delta is non-zero and wastage is strictly negative."""
        if self.quantity_delta == 0:
            raise ValueError("quantity_delta cannot be zero.")
        if self.movement_type == "wastage" and self.quantity_delta >= 0:
            raise ValueError("wastage movement_type requires a negative quantity_delta.")
        return self


class StockMovementResponse(BaseModel):
    """Serialized stock movement ledger entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    product_id: uuid.UUID
    batch_id: uuid.UUID | None
    movement_type: str
    quantity_delta: int
    unit_cost: Decimal | None
    reference_type: str | None
    reference_id: uuid.UUID | None
    idempotency_key: str | None
    notes: str | None
    created_by: uuid.UUID | None
    created_at: datetime


class ProductInventoryStatus(BaseModel):
    """Aggregated stock and expiry view for a single product."""

    product_id: uuid.UUID
    sku: str
    name: str
    category: str
    unit: str
    selling_price: Decimal
    reorder_threshold: int
    target_stock: int
    sellable_stock: int
    expired_stock: int
    expiring_soon_stock: int
    shortage_to_target: int
    needs_reorder: bool
    batches: list[InventoryBatchResponse]


class InventoryOverviewResponse(BaseModel):
    """Shop-wide inventory snapshot with expiry awareness."""

    as_of_date: date
    expiring_within_days: int
    products: list[ProductInventoryStatus]
