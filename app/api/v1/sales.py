"""FastAPI router for transactional sales, reversals, and summaries."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.sales import (
    SaleCreate,
    SaleResponse,
    SaleReverseRequest,
    SalesSummaryResponse,
)
from app.services.sales_service import SalesService

router = APIRouter(prefix="/shops/{shop_id}/sales", tags=["sales"])


@router.post("", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def create_sale(
    payload: SaleCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SaleResponse:
    """Create a sale, deduct non-expired FEFO stock, and compute gross profit."""
    sale = SalesService.create_sale(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    return SaleResponse.model_validate(sale)


@router.get("/summary", response_model=SalesSummaryResponse)
def get_sales_summary(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    as_of_date: Annotated[date | None, Query()] = None,
) -> SalesSummaryResponse:
    """Return daily and monthly completed sales, COGS, and gross profit."""
    return SalesService.get_sales_summary(db, shop_id=ctx.shop.id, as_of_date=as_of_date)


@router.get("", response_model=list[SaleResponse])
def list_sales(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[SaleResponse]:
    """List shop sales ordered newest first."""
    sales = SalesService.list_sales(
        db,
        shop_id=ctx.shop.id,
        status_filter=status_filter,
        limit=limit,
    )
    return [SaleResponse.model_validate(s) for s in sales]


@router.get("/{sale_id}", response_model=SaleResponse)
def get_sale(
    sale_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
) -> SaleResponse:
    """Get a single sale with batch cost breakdown."""
    sale = SalesService.get_sale(db, shop_id=ctx.shop.id, sale_id=sale_id)
    return SaleResponse.model_validate(sale)


@router.post("/{sale_id}/reverse", response_model=SaleResponse)
def reverse_sale(
    sale_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
    payload: SaleReverseRequest | None = None,
) -> SaleResponse:
    """Safely reverse a completed sale and restore inventory batches."""
    sale = SalesService.reverse_sale(
        db,
        shop_id=ctx.shop.id,
        sale_id=sale_id,
        actor_user_id=ctx.user.user_id,
        reason=payload.reason if payload else None,
    )
    return SaleResponse.model_validate(sale)
