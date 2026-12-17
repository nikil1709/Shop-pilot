"""Product catalog, supplier, and supplier pricing ORM models."""

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Product(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Shop-scoped product definition with pricing and stock thresholds."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("shop_id", "sku"),
        CheckConstraint("selling_price >= 0", name="non_negative_selling_price"),
        CheckConstraint("reorder_threshold >= 0", name="non_negative_reorder_threshold"),
        CheckConstraint("target_stock >= 0", name="non_negative_target_stock"),
    )

    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="general")
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="unit")
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reorder_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    target_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Supplier(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Shop-scoped supplier master record."""

    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("shop_id", "name"),
        CheckConstraint("lead_time_days >= 0", name="non_negative_lead_time"),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class SupplierPrice(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Supplier unit price, MOQ, pack size, and stock limits for a product."""

    __tablename__ = "supplier_prices"
    __table_args__ = (
        UniqueConstraint("shop_id", "product_id", "supplier_id"),
        CheckConstraint("unit_cost >= 0", name="non_negative_unit_cost"),
        CheckConstraint("min_order_qty >= 1", name="positive_moq"),
        CheckConstraint("pack_size >= 1", name="positive_pack_size"),
        CheckConstraint(
            "max_stock_limit IS NULL OR max_stock_limit >= 0",
            name="non_negative_max_stock_limit",
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    min_order_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    pack_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_stock_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_preferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
