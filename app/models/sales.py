"""Sales and sale line-item ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Sale(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Completed or reversed point-of-sale transaction."""

    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("shop_id", "sale_number"),
        UniqueConstraint("shop_id", "idempotency_key"),
        CheckConstraint("status IN ('completed', 'reversed')", name="valid_sale_status"),
        CheckConstraint("total_revenue >= 0", name="non_negative_sale_revenue"),
        CheckConstraint("total_cogs >= 0", name="non_negative_sale_cogs"),
    )

    sale_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="cash")
    total_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_cogs: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gross_profit: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
    )


class SaleItem(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Batch-allocated line item belonging to a sale."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="positive_sale_item_quantity"),
        CheckConstraint("unit_selling_price >= 0", name="non_negative_unit_selling_price"),
        CheckConstraint("unit_cost_price >= 0", name="non_negative_unit_cost_price"),
        CheckConstraint("line_revenue >= 0", name="non_negative_line_revenue"),
        CheckConstraint("line_cogs >= 0", name="non_negative_line_cogs"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_cogs: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    sale: Mapped[Sale] = relationship(back_populates="items")
