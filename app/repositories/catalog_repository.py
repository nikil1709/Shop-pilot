"""Repository layer for products, suppliers, and supplier prices."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Product, Supplier, SupplierPrice


class CatalogRepository:
    """Shop-scoped queries for products, suppliers, and supplier prices."""

    @staticmethod
    def get_product(db: Session, *, shop_id: uuid.UUID, product_id: uuid.UUID) -> Product | None:
        """Fetch a single product scoped to shop_id."""
        stmt = select(Product).where(Product.shop_id == shop_id, Product.id == product_id)
        return db.scalar(stmt)

    @staticmethod
    def get_product_by_sku(db: Session, *, shop_id: uuid.UUID, sku: str) -> Product | None:
        """Fetch a product by SKU within a shop."""
        stmt = select(Product).where(Product.shop_id == shop_id, Product.sku == sku)
        return db.scalar(stmt)

    @staticmethod
    def list_products(
        db: Session,
        *,
        shop_id: uuid.UUID,
        include_inactive: bool = False,
        category: str | None = None,
    ) -> list[Product]:
        """List shop products ordered by name."""
        stmt = select(Product).where(Product.shop_id == shop_id)
        if not include_inactive:
            stmt = stmt.where(Product.is_active.is_(True))
        if category:
            stmt = stmt.where(Product.category == category)
        stmt = stmt.order_by(Product.name.asc())
        return list(db.scalars(stmt).all())

    @staticmethod
    def save_product(db: Session, product: Product) -> Product:
        """Persist and commit a product."""
        db.add(product)
        db.commit()
        db.refresh(product)
        return product

    @staticmethod
    def get_supplier(db: Session, *, shop_id: uuid.UUID, supplier_id: uuid.UUID) -> Supplier | None:
        """Fetch a supplier scoped to shop_id."""
        stmt = select(Supplier).where(Supplier.shop_id == shop_id, Supplier.id == supplier_id)
        return db.scalar(stmt)

    @staticmethod
    def get_supplier_by_name(db: Session, *, shop_id: uuid.UUID, name: str) -> Supplier | None:
        """Fetch a supplier by exact name within a shop."""
        stmt = select(Supplier).where(Supplier.shop_id == shop_id, Supplier.name == name)
        return db.scalar(stmt)

    @staticmethod
    def list_suppliers(
        db: Session,
        *,
        shop_id: uuid.UUID,
        include_inactive: bool = False,
    ) -> list[Supplier]:
        """List shop suppliers ordered by name."""
        stmt = select(Supplier).where(Supplier.shop_id == shop_id)
        if not include_inactive:
            stmt = stmt.where(Supplier.is_active.is_(True))
        stmt = stmt.order_by(Supplier.name.asc())
        return list(db.scalars(stmt).all())

    @staticmethod
    def save_supplier(db: Session, supplier: Supplier) -> Supplier:
        """Persist and commit a supplier."""
        db.add(supplier)
        db.commit()
        db.refresh(supplier)
        return supplier

    @staticmethod
    def get_supplier_price(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID,
        supplier_id: uuid.UUID,
    ) -> SupplierPrice | None:
        """Fetch supplier pricing terms for a product/supplier pair in a shop."""
        stmt = select(SupplierPrice).where(
            SupplierPrice.shop_id == shop_id,
            SupplierPrice.product_id == product_id,
            SupplierPrice.supplier_id == supplier_id,
        )
        return db.scalar(stmt)

    @staticmethod
    def list_supplier_prices(
        db: Session,
        *,
        shop_id: uuid.UUID,
        product_id: uuid.UUID | None = None,
    ) -> list[SupplierPrice]:
        """List supplier prices for a shop, optionally filtered by product."""
        stmt = select(SupplierPrice).where(SupplierPrice.shop_id == shop_id)
        if product_id is not None:
            stmt = stmt.where(SupplierPrice.product_id == product_id)
        stmt = stmt.order_by(SupplierPrice.unit_cost.asc())
        return list(db.scalars(stmt).all())

    @staticmethod
    def save_supplier_price(db: Session, price: SupplierPrice) -> SupplierPrice:
        """Persist and commit supplier price terms."""
        db.add(price)
        db.commit()
        db.refresh(price)
        return price
