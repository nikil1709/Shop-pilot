"""Read-only service assembling a consistent BusinessSnapshot for AI agents."""

import hashlib
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.shop import Shop
from app.repositories.catalog_repository import CatalogRepository
from app.repositories.sales_repository import SaleRepository
from app.schemas.agents import (
    BusinessSnapshot,
    SnapshotBatch,
    SnapshotProduct,
    SnapshotProductSalesHistory,
    SnapshotSupplierOption,
)
from app.services.finance_service import FinanceService
from app.services.inventory_service import InventoryService


class SnapshotService:
    """Loads a consistent, read-only database snapshot for multi-agent analysis."""

    @staticmethod
    def build_snapshot(
        db: Session,
        *,
        shop_id: uuid.UUID,
        as_of_date: date | None = None,
        expiring_within_days: int = 7,
        sales_history_days: int = 30,
    ) -> BusinessSnapshot:
        """Load shop, inventory, supplier prices, sales history, and finance into a snapshot."""
        shop = db.scalar(select(Shop).where(Shop.id == shop_id, Shop.is_active.is_(True)))
        if shop is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

        ref_date = as_of_date or datetime.now(UTC).date()
        inventory = InventoryService.get_inventory_overview(
            db,
            shop_id=shop_id,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
            include_empty=False,
        )
        finance = FinanceService.get_finance_summary(
            db,
            shop_id=shop_id,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
        )

        suppliers = {
            s.id: s
            for s in CatalogRepository.list_suppliers(db, shop_id=shop_id, include_inactive=False)
        }
        supplier_prices = CatalogRepository.list_supplier_prices(db, shop_id=shop_id)

        history_start_date = ref_date - timedelta(days=sales_history_days - 1)
        history_start_dt = datetime(
            history_start_date.year,
            history_start_date.month,
            history_start_date.day,
            tzinfo=UTC,
        )
        history_end_date = ref_date + timedelta(days=1)
        history_end_dt = datetime(
            history_end_date.year,
            history_end_date.month,
            history_end_date.day,
            tzinfo=UTC,
        )
        raw_history = SaleRepository.get_product_sales_history(
            db,
            shop_id=shop_id,
            start_dt=history_start_dt,
            end_dt=history_end_dt,
        )

        snapshot_products: list[SnapshotProduct] = []
        sales_history_list: list[SnapshotProductSalesHistory] = []
        missing_data: list[str] = []

        if not finance.budget_configured:
            missing_data.append("no_active_budget")

        supplier_options_by_product: dict[uuid.UUID, list[SnapshotSupplierOption]] = {}
        snapshot_supplier_options: list[SnapshotSupplierOption] = []
        for sp in supplier_prices:
            supplier = suppliers.get(sp.supplier_id)
            if supplier is None:
                continue
            option = SnapshotSupplierOption(
                product_id=sp.product_id,
                supplier_id=sp.supplier_id,
                supplier_name=supplier.name,
                unit_cost=sp.unit_cost,
                min_order_qty=sp.min_order_qty,
                pack_size=sp.pack_size,
                max_stock_limit=sp.max_stock_limit,
                lead_time_days=supplier.lead_time_days,
                is_preferred=sp.is_preferred,
            )
            snapshot_supplier_options.append(option)
            supplier_options_by_product.setdefault(sp.product_id, []).append(option)

        for prod in inventory.products:
            batches = [
                SnapshotBatch(
                    batch_id=b.id,
                    batch_code=b.batch_code,
                    remaining_quantity=b.remaining_quantity,
                    unit_cost=b.unit_cost,
                    expiry_date=b.expiry_date,
                    is_expired=b.is_expired,
                    days_to_expiry=(
                        (b.expiry_date - ref_date).days if b.expiry_date is not None else None
                    ),
                )
                for b in prod.batches
            ]
            excess = max(0, prod.sellable_stock - prod.target_stock)
            is_overstocked = prod.target_stock > 0 and prod.sellable_stock > prod.target_stock

            snapshot_products.append(
                SnapshotProduct(
                    product_id=prod.product_id,
                    sku=prod.sku,
                    name=prod.name,
                    category=prod.category,
                    unit=prod.unit,
                    selling_price=prod.selling_price,
                    reorder_threshold=prod.reorder_threshold,
                    target_stock=prod.target_stock,
                    sellable_stock=prod.sellable_stock,
                    expired_stock=prod.expired_stock,
                    expiring_soon_stock=prod.expiring_soon_stock,
                    shortage_to_target=prod.shortage_to_target,
                    excess_over_target=excess,
                    needs_reorder=prod.needs_reorder,
                    is_overstocked=is_overstocked,
                    batches=batches,
                )
            )

            hist = raw_history.get(prod.product_id)
            if hist is None:
                missing_data.append(f"no_sales_history_for_{prod.sku}")
                sales_history_list.append(
                    SnapshotProductSalesHistory(
                        product_id=prod.product_id,
                        units_sold_period=0,
                        revenue_period=Decimal("0.00"),
                        cogs_period=Decimal("0.00"),
                        daily_avg_units=Decimal("0.000"),
                        days_with_sales=0,
                        has_history=False,
                    )
                )
            else:
                units, rev, cogs, active_days = hist
                daily_avg = (Decimal(units) / Decimal(sales_history_days)).quantize(
                    Decimal("0.001")
                )
                sales_history_list.append(
                    SnapshotProductSalesHistory(
                        product_id=prod.product_id,
                        units_sold_period=units,
                        revenue_period=rev,
                        cogs_period=cogs,
                        daily_avg_units=daily_avg,
                        days_with_sales=active_days,
                        has_history=True,
                    )
                )

            if prod.product_id not in supplier_options_by_product:
                missing_data.append(f"no_supplier_price_for_{prod.sku}")

        draft = BusinessSnapshot(
            snapshot_hash="",
            shop_id=shop.id,
            shop_name=shop.name,
            shop_type=shop.shop_type,
            currency=shop.currency,
            locale=shop.locale,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
            sales_history_days=sales_history_days,
            products=snapshot_products,
            supplier_options=snapshot_supplier_options,
            sales_history=sales_history_list,
            finance=finance,
            missing_data=missing_data,
        )
        canonical_payload = draft.model_dump(mode="json", exclude={"snapshot_hash"})
        canonical = json.dumps(canonical_payload, sort_keys=True)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return draft.model_copy(update={"snapshot_hash": digest})
