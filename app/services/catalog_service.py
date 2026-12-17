"""Service layer for products, suppliers, and supplier pricing."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, SupplierPrice
from app.repositories.catalog_repository import CatalogRepository
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.catalog import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    SupplierCreate,
    SupplierPriceUpsert,
)


class CatalogService:
    """Business rules for shop-scoped products, suppliers, and price terms."""

    @staticmethod
    def _product_response(product: Product, current_stock: int) -> ProductResponse:
        return ProductResponse(
            id=product.id,
            shop_id=product.shop_id,
            sku=product.sku,
            name=product.name,
            category=product.category,
            unit=product.unit,
            selling_price=product.selling_price,
            reorder_threshold=product.reorder_threshold,
            target_stock=product.target_stock,
            is_active=product.is_active,
            current_stock=current_stock,
            created_at=product.created_at,
            updated_at=product.updated_at,
        )

    @classmethod
    def create_product(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: ProductCreate,
    ) -> ProductResponse:
        """Create a product with unique SKU validation per shop."""
        sku = payload.sku.strip()
        if CatalogRepository.get_product_by_sku(db, shop_id=shop_id, sku=sku) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Product with SKU '{sku}' already exists in this shop.",
            )

        product = Product(
            shop_id=shop_id,
            sku=sku,
            name=payload.name.strip(),
            category=payload.category.strip(),
            unit=payload.unit.strip(),
            selling_price=payload.selling_price,
            reorder_threshold=payload.reorder_threshold,
            target_stock=payload.target_stock,
        )
        saved = CatalogRepository.save_product(db, product)
        return cls._product_response(saved, 0)

    @classmethod
    def list_products(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        include_inactive: bool = False,
        category: str | None = None,
    ) -> list[ProductResponse]:
        """List shop products enriched with current non-expired stock."""
        products = CatalogRepository.list_products(
            db,
            shop_id=shop_id,
            include_inactive=include_inactive,
            category=category,
        )
        today = datetime.now(UTC).date()
        stock_map = InventoryRepository.get_sellable_stock_map(
            db,
            shop_id=shop_id,
            as_of_date=today,
        )
        return [cls._product_response(p, stock_map.get(p.id, 0)) for p in products]

    @classmethod
    def get_product(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> ProductResponse:
        """Get a single shop product with current sellable stock."""
        product = CatalogRepository.get_product(db, shop_id=shop_id, product_id=product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        today = datetime.now(UTC).date()
        stock_map = InventoryRepository.get_sellable_stock_map(
            db,
            shop_id=shop_id,
            as_of_date=today,
        )
        return cls._product_response(product, stock_map.get(product.id, 0))

    @classmethod
    def update_product(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
        payload: ProductUpdate,
    ) -> ProductResponse:
        """Update product attributes while preserving shop-unique SKU."""
        product = CatalogRepository.get_product(db, shop_id=shop_id, product_id=product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "sku" in updates and isinstance(updates["sku"], str):
            new_sku = updates["sku"].strip()
            existing = CatalogRepository.get_product_by_sku(db, shop_id=shop_id, sku=new_sku)
            if existing is not None and existing.id != product.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Product with SKU '{new_sku}' already exists in this shop.",
                )
            updates["sku"] = new_sku

        for field in ("name", "category", "unit"):
            if field in updates and isinstance(updates[field], str):
                updates[field] = updates[field].strip()

        for field, value in updates.items():
            setattr(product, field, value)

        saved = CatalogRepository.save_product(db, product)
        today = datetime.now(UTC).date()
        stock_map = InventoryRepository.get_sellable_stock_map(
            db,
            shop_id=shop_id,
            as_of_date=today,
        )
        return cls._product_response(saved, stock_map.get(saved.id, 0))

    @classmethod
    def deactivate_product(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> ProductResponse:
        """Soft-deactivate a product to preserve historical sales and batch integrity."""
        return cls.update_product(
            db,
            shop_id=shop_id,
            product_id=product_id,
            payload=ProductUpdate(is_active=False),
        )

    @staticmethod
    def create_supplier(
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: SupplierCreate,
    ) -> Supplier:
        """Create a shop-scoped supplier."""
        name = payload.name.strip()
        if CatalogRepository.get_supplier_by_name(db, shop_id=shop_id, name=name) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Supplier '{name}' already exists in this shop.",
            )
        supplier = Supplier(
            shop_id=shop_id,
            name=name,
            phone=payload.phone,
            email=payload.email,
            lead_time_days=payload.lead_time_days,
            notes=payload.notes,
        )
        return CatalogRepository.save_supplier(db, supplier)

    @staticmethod
    def list_suppliers(
        db: Session,
        *,
        shop_id: uuid.UUID,
        include_inactive: bool = False,
    ) -> list[Supplier]:
        """List shop suppliers."""
        return CatalogRepository.list_suppliers(
            db,
            shop_id=shop_id,
            include_inactive=include_inactive,
        )

    @staticmethod
    def upsert_supplier_price(
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: SupplierPriceUpsert,
    ) -> SupplierPrice:
        """Create or update supplier terms for a shop's product and supplier."""
        if (
            CatalogRepository.get_product(db, shop_id=shop_id, product_id=payload.product_id)
            is None
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
        if (
            CatalogRepository.get_supplier(db, shop_id=shop_id, supplier_id=payload.supplier_id)
            is None
        ):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

        existing = CatalogRepository.get_supplier_price(
            db,
            shop_id=shop_id,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
        )
        if existing is not None:
            existing.unit_cost = payload.unit_cost
            existing.min_order_qty = payload.min_order_qty
            existing.pack_size = payload.pack_size
            existing.max_stock_limit = payload.max_stock_limit
            existing.is_preferred = payload.is_preferred
            return CatalogRepository.save_supplier_price(db, existing)

        price = SupplierPrice(
            shop_id=shop_id,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
            unit_cost=payload.unit_cost,
            min_order_qty=payload.min_order_qty,
            pack_size=payload.pack_size,
            max_stock_limit=payload.max_stock_limit,
            is_preferred=payload.is_preferred,
        )
        return CatalogRepository.save_supplier_price(db, price)

    @staticmethod
    def list_supplier_prices(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
    ) -> list[SupplierPrice]:
        """List supplier pricing terms for a shop."""
        return CatalogRepository.list_supplier_prices(
            db,
            shop_id=shop_id,
            product_id=product_id,
        )
