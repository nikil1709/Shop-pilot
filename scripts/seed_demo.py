"""Idempotent seed script creating the realistic ShopPilot demo kirana shop."""

import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_engine_from_url
from app.models.catalog import Product
from app.models.shop import Shop
from app.schemas.catalog import ProductCreate, SupplierCreate, SupplierPriceUpsert
from app.schemas.finance import BudgetUpsert, ExpenseCreate
from app.schemas.inventory import InventoryBatchCreate
from app.schemas.sales import SaleCreate, SaleItemInput
from app.schemas.shop import ShopCreate
from app.services.catalog_service import CatalogService
from app.services.finance_service import FinanceService
from app.services.inventory_service import InventoryService
from app.services.sales_service import SalesService
from app.services.shop_service import ShopService

DEMO_OWNER_USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
DEMO_SHOP_NAME = "Kaveri Kirana & General Store"


def seed_demo_shop(
    db: Session,
    *,
    owner_user_id: uuid.UUID = DEMO_OWNER_USER_ID,
    as_of_date: date | None = None,
) -> Shop:
    """Populate the demo kirana store with explicit stock, expiry, overstock, and budget."""
    existing = db.scalar(select(Shop).where(Shop.name == DEMO_SHOP_NAME))
    if existing is not None:
        return existing

    ref_date = as_of_date or datetime.now(UTC).date()
    shop_resp = ShopService.create_shop(
        db,
        owner_user_id=owner_user_id,
        payload=ShopCreate(
            name=DEMO_SHOP_NAME,
            shop_type="kirana",
            currency="INR",
            locale="en-IN",
            address="14 Gandhi Bazaar Main Road, Bengaluru",
            phone="+91-98450-12345",
        ),
    )
    shop_id = shop_resp.id

    # Create products matching Section 11 target & ending stock requirements:
    # - Rice: 5 units left, target 25
    # - Milk: 3 units left, target 30 (upcoming expiry)
    # - Biscuits: 80 units left, target 40 (overstock scenario)
    # - Cooking oil: 5 units left, target 20
    rice = CatalogService.create_product(
        db,
        shop_id=shop_id,
        payload=ProductCreate(
            sku="RICE-01",
            name="Rice",
            category="staples",
            unit="bag (2kg)",
            selling_price=Decimal("130.00"),
            reorder_threshold=10,
            target_stock=25,
        ),
    )
    milk = CatalogService.create_product(
        db,
        shop_id=shop_id,
        payload=ProductCreate(
            sku="MILK-01",
            name="Milk",
            category="dairy",
            unit="pack (1L)",
            selling_price=Decimal("95.00"),
            reorder_threshold=10,
            target_stock=30,
        ),
    )
    biscuits = CatalogService.create_product(
        db,
        shop_id=shop_id,
        payload=ProductCreate(
            sku="BIS-01",
            name="Biscuits",
            category="snacks",
            unit="pack",
            selling_price=Decimal("25.00"),
            reorder_threshold=15,
            target_stock=40,
        ),
    )
    cooking_oil = CatalogService.create_product(
        db,
        shop_id=shop_id,
        payload=ProductCreate(
            sku="OIL-01",
            name="Cooking oil",
            category="staples",
            unit="bottle (1L)",
            selling_price=Decimal("220.00"),
            reorder_threshold=8,
            target_stock=20,
        ),
    )

    supplier = CatalogService.create_supplier(
        db,
        shop_id=shop_id,
        payload=SupplierCreate(
            name="Cauvery Wholesale Distributors",
            phone="+91-98450-67890",
            lead_time_days=1,
            notes="Primary daily FMCG and staples supplier",
        ),
    )

    # Supplier unit costs yielding ~₹7,010 proposed restock for shortages (20*100 + 27*80 + 15*190)
    for prod_id, unit_cost, moq, pack_size, max_limit in [
        (rice.id, Decimal("100.00"), 5, 5, 40),
        (milk.id, Decimal("80.00"), 6, 3, 36),
        (biscuits.id, Decimal("15.00"), 10, 10, 90),
        (cooking_oil.id, Decimal("190.00"), 5, 5, 30),
    ]:
        CatalogService.upsert_supplier_price(
            db,
            shop_id=shop_id,
            payload=SupplierPriceUpsert(
                product_id=prod_id,
                supplier_id=supplier.id,
                unit_cost=unit_cost,
                min_order_qty=moq,
                pack_size=pack_size,
                max_stock_limit=max_limit,
                is_preferred=True,
            ),
        )

    # Receive batches (including historical sold units so ending stock hits Section 11 targets)
    InventoryService.receive_batch(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=InventoryBatchCreate(
            product_id=rice.id,
            supplier_id=supplier.id,
            batch_code="RICE-B1",
            received_quantity=25,  # 20 sold -> 5 remaining
            unit_cost=Decimal("100.00"),
        ),
    )
    InventoryService.receive_batch(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=InventoryBatchCreate(
            product_id=milk.id,
            supplier_id=supplier.id,
            batch_code="MILK-EXP-B1",
            received_quantity=23,  # 20 sold -> 3 remaining expiring in 2 days
            unit_cost=Decimal("80.00"),
            expiry_date=ref_date + timedelta(days=2),
        ),
    )
    InventoryService.receive_batch(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=InventoryBatchCreate(
            product_id=biscuits.id,
            supplier_id=supplier.id,
            batch_code="BIS-OVER-B1",
            received_quantity=85,  # 5 sold -> 80 remaining (overstocked vs target 40)
            unit_cost=Decimal("15.00"),
            expiry_date=ref_date + timedelta(days=60),
        ),
    )
    InventoryService.receive_batch(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=InventoryBatchCreate(
            product_id=cooking_oil.id,
            supplier_id=supplier.id,
            batch_code="OIL-B1",
            received_quantity=15,  # 10 sold -> 5 remaining
            unit_cost=Decimal("190.00"),
        ),
    )

    # Record realistic completed sales history leaving exact Section 11 initial stock
    SalesService.create_sale(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=SaleCreate(
            items=[
                SaleItemInput(product_id=rice.id, quantity=20),
                SaleItemInput(product_id=milk.id, quantity=20),
                SaleItemInput(product_id=biscuits.id, quantity=5),
                SaleItemInput(product_id=cooking_oil.id, quantity=10),
            ],
            payment_method="upi",
            notes="Seeded weekly sales history",
        ),
        idempotency_key="demo-seed-sales-1",
        as_of_date=ref_date,
    )

    # Record operating expense and active budget (₹5,000 total, ₹500 reserve -> ₹4,500 spendable)
    FinanceService.record_expense(
        db,
        shop_id=shop_id,
        actor_user_id=owner_user_id,
        payload=ExpenseCreate(
            category="utilities",
            description="Shop electricity and cold-storage bill",
            amount=Decimal("450.00"),
            expense_date=ref_date,
        ),
        idempotency_key="demo-seed-expense-1",
    )

    FinanceService.upsert_budget(
        db,
        shop_id=shop_id,
        payload=BudgetUpsert(
            period_start=ref_date.replace(day=1),
            period_end=ref_date + timedelta(days=15),
            total_budget=Decimal("5000.00"),
            minimum_cash_reserve=Decimal("500.00"),
        ),
    )

    shop = db.scalar(select(Shop).where(Shop.id == shop_id))
    assert shop is not None
    # Verify final stock count matches Section 11 contract
    products_count = len(list(db.scalars(select(Product).where(Product.shop_id == shop_id)).all()))
    assert products_count == 4
    return shop


def main() -> int:
    """CLI entry point for seeding the demo shop against configured DATABASE_URL."""
    settings = get_settings()
    if not settings.database_configured or not settings.database_url:
        print("Error: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    engine = create_engine_from_url(settings.database_url)
    with Session(engine) as session:
        shop = seed_demo_shop(session)
        print(f"Seeded demo shop '{shop.name}' (id={shop.id}) for owner {DEMO_OWNER_USER_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
