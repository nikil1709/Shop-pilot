"""FastAPI router for shop-scoped products, suppliers, and supplier prices."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.catalog import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    SupplierCreate,
    SupplierPriceResponse,
    SupplierPriceUpsert,
    SupplierResponse,
)
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/shops/{shop_id}", tags=["catalog"])


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> ProductResponse:
    """Create a product in the authorized shop."""
    return CatalogService.create_product(db, shop_id=ctx.shop.id, payload=payload)


@router.get("/products", response_model=list[ProductResponse])
def list_products(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    include_inactive: Annotated[bool, Query()] = False,
    category: Annotated[str | None, Query()] = None,
) -> list[ProductResponse]:
    """List products for the authorized shop."""
    return CatalogService.list_products(
        db,
        shop_id=ctx.shop.id,
        include_inactive=include_inactive,
        category=category,
    )


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
) -> ProductResponse:
    """Get a single product in the authorized shop."""
    return CatalogService.get_product(db, shop_id=ctx.shop.id, product_id=product_id)


@router.patch("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> ProductResponse:
    """Update product details or reorder/target thresholds."""
    return CatalogService.update_product(
        db,
        shop_id=ctx.shop.id,
        product_id=product_id,
        payload=payload,
    )


@router.delete("/products/{product_id}", response_model=ProductResponse)
def deactivate_product(
    product_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> ProductResponse:
    """Soft-deactivate a product."""
    return CatalogService.deactivate_product(db, shop_id=ctx.shop.id, product_id=product_id)


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> SupplierResponse:
    """Create a supplier in the authorized shop."""
    supplier = CatalogService.create_supplier(db, shop_id=ctx.shop.id, payload=payload)
    return SupplierResponse.model_validate(supplier)


@router.get("/suppliers", response_model=list[SupplierResponse])
def list_suppliers(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    include_inactive: Annotated[bool, Query()] = False,
) -> list[SupplierResponse]:
    """List suppliers for the authorized shop."""
    suppliers = CatalogService.list_suppliers(
        db,
        shop_id=ctx.shop.id,
        include_inactive=include_inactive,
    )
    return [SupplierResponse.model_validate(s) for s in suppliers]


@router.put("/supplier-prices", response_model=SupplierPriceResponse)
def upsert_supplier_price(
    payload: SupplierPriceUpsert,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> SupplierPriceResponse:
    """Create or update supplier pricing, MOQ, pack size, and max stock limit."""
    price = CatalogService.upsert_supplier_price(db, shop_id=ctx.shop.id, payload=payload)
    return SupplierPriceResponse.model_validate(price)


@router.get("/supplier-prices", response_model=list[SupplierPriceResponse])
def list_supplier_prices(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    product_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[SupplierPriceResponse]:
    """List supplier pricing terms for the authorized shop."""
    prices = CatalogService.list_supplier_prices(
        db,
        shop_id=ctx.shop.id,
        product_id=product_id,
    )
    return [SupplierPriceResponse.model_validate(p) for p in prices]
