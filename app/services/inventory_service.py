"""Service layer for inventory batches, expiry awareness, and stock movements."""

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.inventory import InventoryBatch, StockMovement
from app.repositories.catalog_repository import CatalogRepository
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.inventory import (
    InventoryBatchCreate,
    InventoryBatchResponse,
    InventoryOverviewResponse,
    ProductInventoryStatus,
    StockMovementCreate,
)


class InventoryService:
    """Handles batch receipts, non-negative stock movements, and expiry summaries."""

    @staticmethod
    def _batch_response(batch: InventoryBatch, *, as_of_date: date) -> InventoryBatchResponse:
        is_expired = batch.expiry_date is not None and batch.expiry_date < as_of_date
        return InventoryBatchResponse(
            id=batch.id,
            shop_id=batch.shop_id,
            product_id=batch.product_id,
            supplier_id=batch.supplier_id,
            batch_code=batch.batch_code,
            received_quantity=batch.received_quantity,
            remaining_quantity=batch.remaining_quantity,
            unit_cost=batch.unit_cost,
            expiry_date=batch.expiry_date,
            received_at=batch.received_at,
            is_expired=is_expired,
            created_at=batch.created_at,
            updated_at=batch.updated_at,
        )

    @classmethod
    def receive_batch(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: InventoryBatchCreate,
        idempotency_key: str | None = None,
    ) -> InventoryBatchResponse:
        """Receive a stock batch and log an immutable purchase_in stock movement."""
        today = datetime.now(UTC).date()
        if idempotency_key:
            existing_movement = InventoryRepository.get_movement_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing_movement is not None and existing_movement.batch_id is not None:
                existing_batch = InventoryRepository.get_batch(
                    db,
                    shop_id=shop_id,
                    batch_id=existing_movement.batch_id,
                )
                if existing_batch is not None:
                    return cls._batch_response(existing_batch, as_of_date=today)

        product = CatalogRepository.get_product(db, shop_id=shop_id, product_id=payload.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        if payload.supplier_id is not None:
            supplier = CatalogRepository.get_supplier(
                db,
                shop_id=shop_id,
                supplier_id=payload.supplier_id,
            )
            if supplier is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Supplier not found.",
                )

        batch = InventoryBatch(
            shop_id=shop_id,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
            batch_code=payload.batch_code.strip(),
            received_quantity=payload.received_quantity,
            remaining_quantity=payload.received_quantity,
            unit_cost=payload.unit_cost,
            expiry_date=payload.expiry_date,
            received_at=payload.received_at or datetime.now(UTC),
        )
        db.add(batch)
        db.flush()

        movement = StockMovement(
            shop_id=shop_id,
            product_id=payload.product_id,
            batch_id=batch.id,
            movement_type="purchase_in",
            quantity_delta=payload.received_quantity,
            unit_cost=payload.unit_cost,
            reference_type="batch_receipt",
            reference_id=batch.id,
            idempotency_key=idempotency_key,
            notes=payload.notes,
            created_by=actor_user_id,
        )
        db.add(movement)
        db.commit()
        db.refresh(batch)
        return cls._batch_response(batch, as_of_date=today)

    @classmethod
    def record_stock_movement(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: StockMovementCreate,
        idempotency_key: str | None = None,
    ) -> StockMovement:
        """Apply an adjustment or wastage movement while enforcing non-negative stock."""
        if idempotency_key:
            existing = InventoryRepository.get_movement_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing is not None:
                return existing

        product = CatalogRepository.get_product(db, shop_id=shop_id, product_id=payload.product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        if payload.batch_id is not None:
            batch = InventoryRepository.get_batch(
                db,
                shop_id=shop_id,
                batch_id=payload.batch_id,
                for_update=True,
            )
            if batch is None or batch.product_id != payload.product_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Inventory batch not found for this product.",
                )
            new_remaining = batch.remaining_quantity + payload.quantity_delta
            if new_remaining < 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Insufficient batch stock: available {batch.remaining_quantity}, "
                        f"requested change {payload.quantity_delta}."
                    ),
                )
            if new_remaining > batch.received_quantity:
                batch.received_quantity = new_remaining
            batch.remaining_quantity = new_remaining
            db.add(batch)

            movement = StockMovement(
                shop_id=shop_id,
                product_id=payload.product_id,
                batch_id=batch.id,
                movement_type=payload.movement_type,
                quantity_delta=payload.quantity_delta,
                unit_cost=batch.unit_cost,
                reference_type="manual_movement",
                idempotency_key=idempotency_key,
                notes=payload.notes,
                created_by=actor_user_id,
            )
            db.add(movement)
            db.commit()
            db.refresh(movement)
            return movement

        if payload.quantity_delta > 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Positive stock additions without batch_id must use /inventory/batches.",
            )

        batches = InventoryRepository.get_active_batches_for_update(
            db,
            shop_id=shop_id,
            product_id=payload.product_id,
        )
        total_available = sum(b.remaining_quantity for b in batches)
        needed = abs(payload.quantity_delta)
        if total_available < needed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Insufficient stock for {product.name}: available {total_available}, "
                    f"requested reduction {needed}."
                ),
            )

        remaining_to_deduct = needed
        touched_batches: list[uuid.UUID] = []
        for batch in batches:
            if remaining_to_deduct == 0:
                break
            take = min(batch.remaining_quantity, remaining_to_deduct)
            batch.remaining_quantity -= take
            remaining_to_deduct -= take
            touched_batches.append(batch.id)
            db.add(batch)

        movement = StockMovement(
            shop_id=shop_id,
            product_id=payload.product_id,
            batch_id=touched_batches[0] if len(touched_batches) == 1 else None,
            movement_type=payload.movement_type,
            quantity_delta=payload.quantity_delta,
            unit_cost=None,
            reference_type="manual_movement",
            idempotency_key=idempotency_key,
            notes=payload.notes,
            created_by=actor_user_id,
        )
        db.add(movement)
        db.commit()
        db.refresh(movement)
        return movement

    @staticmethod
    def list_movements(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
        movement_type: str | None = None,
        limit: int = 100,
    ) -> list[StockMovement]:
        """List stock movements for a shop."""
        return InventoryRepository.list_movements(
            db,
            shop_id=shop_id,
            product_id=product_id,
            movement_type=movement_type,
            limit=limit,
        )

    @classmethod
    def get_inventory_overview(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        as_of_date: date | None = None,
        expiring_within_days: int = 7,
        include_empty: bool = False,
    ) -> InventoryOverviewResponse:
        """Compute sellable, expired, and soon-to-expire stock per active product."""
        ref_date = as_of_date or datetime.now(UTC).date()
        soon_cutoff = ref_date + timedelta(days=expiring_within_days)

        products = CatalogRepository.list_products(db, shop_id=shop_id, include_inactive=False)
        batches = InventoryRepository.list_batches_for_shop(
            db,
            shop_id=shop_id,
            include_empty=include_empty,
        )

        batches_by_product: dict[uuid.UUID, list[InventoryBatch]] = {}
        for batch in batches:
            batches_by_product.setdefault(batch.product_id, []).append(batch)

        statuses: list[ProductInventoryStatus] = []
        for product in products:
            product_batches = batches_by_product.get(product.id, [])
            sellable_stock = 0
            expired_stock = 0
            expiring_soon_stock = 0
            serialized_batches: list[InventoryBatchResponse] = []

            for batch in product_batches:
                serialized_batches.append(cls._batch_response(batch, as_of_date=ref_date))
                if batch.expiry_date is not None and batch.expiry_date < ref_date:
                    expired_stock += batch.remaining_quantity
                else:
                    sellable_stock += batch.remaining_quantity
                    if batch.expiry_date is not None and batch.expiry_date <= soon_cutoff:
                        expiring_soon_stock += batch.remaining_quantity

            statuses.append(
                ProductInventoryStatus(
                    product_id=product.id,
                    sku=product.sku,
                    name=product.name,
                    category=product.category,
                    unit=product.unit,
                    selling_price=product.selling_price,
                    reorder_threshold=product.reorder_threshold,
                    target_stock=product.target_stock,
                    sellable_stock=sellable_stock,
                    expired_stock=expired_stock,
                    expiring_soon_stock=expiring_soon_stock,
                    shortage_to_target=max(0, product.target_stock - sellable_stock),
                    needs_reorder=sellable_stock <= product.reorder_threshold,
                    batches=serialized_batches,
                )
            )

        return InventoryOverviewResponse(
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
            products=statuses,
        )
