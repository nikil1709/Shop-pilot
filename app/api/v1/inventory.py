"""FastAPI router for inventory batches, expiry overview, and stock movements."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.inventory import (
    InventoryBatchCreate,
    InventoryBatchResponse,
    InventoryOverviewResponse,
    StockMovementCreate,
    StockMovementResponse,
)
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/shops/{shop_id}", tags=["inventory"])


@router.get("/inventory", response_model=InventoryOverviewResponse)
def get_inventory_overview(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    as_of_date: Annotated[date | None, Query()] = None,
    expiring_within_days: Annotated[int, Query(ge=0, le=365)] = 7,
    include_empty: Annotated[bool, Query()] = False,
) -> InventoryOverviewResponse:
    """Return sellable stock, near-expiry quantities, expired stock, and batch details."""
    return InventoryService.get_inventory_overview(
        db,
        shop_id=ctx.shop.id,
        as_of_date=as_of_date,
        expiring_within_days=expiring_within_days,
        include_empty=include_empty,
    )


@router.post(
    "/inventory/batches",
    response_model=InventoryBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def receive_inventory_batch(
    payload: InventoryBatchCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> InventoryBatchResponse:
    """Receive a new inventory batch and record a purchase_in stock movement."""
    return InventoryService.receive_batch(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/stock-movements",
    response_model=StockMovementResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_stock_movement(
    payload: StockMovementCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> StockMovementResponse:
    """Record a manual adjustment or wastage movement with non-negative stock enforcement."""
    movement = InventoryService.record_stock_movement(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    return StockMovementResponse.model_validate(movement)


@router.get("/stock-movements", response_model=list[StockMovementResponse])
def list_stock_movements(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    product_id: Annotated[uuid.UUID | None, Query()] = None,
    movement_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[StockMovementResponse]:
    """Query the immutable stock movement ledger for the authorized shop."""
    movements = InventoryService.list_movements(
        db,
        shop_id=ctx.shop.id,
        product_id=product_id,
        movement_type=movement_type,
        limit=limit,
    )
    return [StockMovementResponse.model_validate(m) for m in movements]
