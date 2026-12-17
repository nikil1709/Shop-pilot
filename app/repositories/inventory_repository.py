"""Repository layer for inventory batches and immutable stock movements."""

import uuid
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import InventoryBatch, StockMovement


class InventoryRepository:
    """Shop-scoped queries for batches and stock movements."""

    @staticmethod
    def get_batch(
        db: Session,
        *,
        shop_id: uuid.UUID,
        batch_id: uuid.UUID,
        for_update: bool = False,
    ) -> InventoryBatch | None:
        """Fetch an inventory batch scoped to shop_id."""
        stmt = select(InventoryBatch).where(
            InventoryBatch.shop_id == shop_id,
            InventoryBatch.id == batch_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    @staticmethod
    def list_batches_for_shop(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
        include_empty: bool = False,
    ) -> list[InventoryBatch]:
        """List batches ordered by FEFO (earliest expiry first, nulls last)."""
        stmt = select(InventoryBatch).where(InventoryBatch.shop_id == shop_id)
        if product_id is not None:
            stmt = stmt.where(InventoryBatch.product_id == product_id)
        if not include_empty:
            stmt = stmt.where(InventoryBatch.remaining_quantity > 0)
        stmt = stmt.order_by(
            InventoryBatch.expiry_date.asc().nulls_last(),
            InventoryBatch.received_at.asc(),
            InventoryBatch.created_at.asc(),
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_sellable_batches_for_update(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
        as_of_date: date,
    ) -> list[InventoryBatch]:
        """Lock and return non-expired batches with remaining stock in FEFO order."""
        stmt = (
            select(InventoryBatch)
            .where(
                InventoryBatch.shop_id == shop_id,
                InventoryBatch.product_id == product_id,
                InventoryBatch.remaining_quantity > 0,
                or_(
                    InventoryBatch.expiry_date.is_(None),
                    InventoryBatch.expiry_date >= as_of_date,
                ),
            )
            .order_by(
                InventoryBatch.expiry_date.asc().nulls_last(),
                InventoryBatch.received_at.asc(),
                InventoryBatch.created_at.asc(),
            )
            .with_for_update()
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_active_batches_for_update(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> list[InventoryBatch]:
        """Lock and return all batches with remaining stock (including expired, for wastage/adj)."""
        stmt = (
            select(InventoryBatch)
            .where(
                InventoryBatch.shop_id == shop_id,
                InventoryBatch.product_id == product_id,
                InventoryBatch.remaining_quantity > 0,
            )
            .order_by(
                InventoryBatch.expiry_date.asc().nulls_last(),
                InventoryBatch.received_at.asc(),
                InventoryBatch.created_at.asc(),
            )
            .with_for_update()
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_sellable_stock_map(
        db: Session,
        *,
        shop_id: uuid.UUID,
        as_of_date: date,
    ) -> dict[uuid.UUID, int]:
        """Return total non-expired remaining stock grouped by product_id."""
        stmt = (
            select(
                InventoryBatch.product_id,
                func.coalesce(func.sum(InventoryBatch.remaining_quantity), 0),
            )
            .where(
                InventoryBatch.shop_id == shop_id,
                InventoryBatch.remaining_quantity > 0,
                or_(
                    InventoryBatch.expiry_date.is_(None),
                    InventoryBatch.expiry_date >= as_of_date,
                ),
            )
            .group_by(InventoryBatch.product_id)
        )
        return {row[0]: int(row[1]) for row in db.execute(stmt).all()}

    @staticmethod
    def get_movement_by_idempotency_key(
        db: Session,
        *,
        shop_id: uuid.UUID,
        idempotency_key: str,
    ) -> StockMovement | None:
        """Fetch an existing stock movement matching an idempotency key."""
        stmt = select(StockMovement).where(
            StockMovement.shop_id == shop_id,
            StockMovement.idempotency_key == idempotency_key,
        )
        return db.scalar(stmt)

    @staticmethod
    def list_movements(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
        movement_type: str | None = None,
        limit: int = 100,
    ) -> list[StockMovement]:
        """List stock movements for a shop ordered newest first."""
        stmt = select(StockMovement).where(StockMovement.shop_id == shop_id)
        if product_id is not None:
            stmt = stmt.where(StockMovement.product_id == product_id)
        if movement_type:
            stmt = stmt.where(StockMovement.movement_type == movement_type)
        stmt = stmt.order_by(StockMovement.created_at.desc()).limit(limit)
        return list(db.scalars(stmt).all())
