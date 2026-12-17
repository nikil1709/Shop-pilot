"""Pydantic v2 schemas for products, suppliers, and supplier pricing."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    """Create a shop-scoped product."""

    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(default="general", min_length=1, max_length=80)
    unit: str = Field(default="unit", min_length=1, max_length=32)
    selling_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    reorder_threshold: int = Field(default=5, ge=0)
    target_stock: int = Field(default=20, ge=0)


class ProductUpdate(BaseModel):
    """Partial update for a product."""

    sku: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    selling_price: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    reorder_threshold: int | None = Field(default=None, ge=0)
    target_stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductResponse(BaseModel):
    """Serialized product with optional current sellable stock."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    sku: str
    name: str
    category: str
    unit: str
    selling_price: Decimal
    reorder_threshold: int
    target_stock: int
    is_active: bool
    current_stock: int = 0
    created_at: datetime
    updated_at: datetime


class SupplierCreate(BaseModel):
    """Create a shop-scoped supplier."""

    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=160)
    lead_time_days: int = Field(default=1, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class SupplierResponse(BaseModel):
    """Serialized supplier record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    name: str
    phone: str | None
    email: str | None
    lead_time_days: int
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SupplierPriceUpsert(BaseModel):
    """Upsert supplier terms for a product."""

    product_id: uuid.UUID
    supplier_id: uuid.UUID
    unit_cost: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    min_order_qty: int = Field(default=1, ge=1)
    pack_size: int = Field(default=1, ge=1)
    max_stock_limit: int | None = Field(default=None, ge=0)
    is_preferred: bool = False


class SupplierPriceResponse(BaseModel):
    """Serialized supplier price terms."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    product_id: uuid.UUID
    supplier_id: uuid.UUID
    unit_cost: Decimal
    min_order_qty: int
    pack_size: int
    max_stock_limit: int | None
    is_preferred: bool
    created_at: datetime
    updated_at: datetime
