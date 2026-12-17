"""Batch inventory and immutable stock movement ORM models."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class InventoryBatch(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Tracked inventory batch with unit cost and optional expiry date."""

    __tablename__ = "inventory_batches"
    __table_args__ = (
        CheckConstraint("received_quantity > 0", name="positive_received_quantity"),
        CheckConstraint("remaining_quantity >= 0", name="non_negative_remaining_quantity"),
        CheckConstraint(
            "remaining_quantity <= received_quantity",
            name="remaining_lte_received",
        ),
        CheckConstraint("unit_cost >= 0", name="non_negative_batch_unit_cost"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    batch_code: Mapped[str] = mapped_column(String(64), nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class StockMovement(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Immutable audit ledger of every inventory quantity change."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        CheckConstraint("quantity_delta != 0", name="non_zero_quantity_delta"),
        CheckConstraint(
            "movement_type IN ('purchase_in', 'sale_out', 'sale_reversal_in', "
            "'adjustment', 'wastage')",
            name="valid_movement_type",
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    reference_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
