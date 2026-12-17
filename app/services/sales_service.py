"""Service layer for transactional sales, FEFO stock deduction, profit, and reversals."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.inventory import StockMovement
from app.models.sales import Sale, SaleItem
from app.repositories.catalog_repository import CatalogRepository
from app.repositories.inventory_repository import InventoryRepository
from app.repositories.sales_repository import SaleRepository
from app.schemas.sales import (
    PeriodSalesMetrics,
    SaleCreate,
    SalesSummaryResponse,
)


class SalesService:
    """Transactional sales processing with FEFO batch allocation and cost accounting."""

    @staticmethod
    def _generate_sale_number() -> str:
        ts = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        suffix = uuid.uuid4().hex[:6].upper()
        return f"SALE-{ts}-{suffix}"

    @classmethod
    def create_sale(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: SaleCreate,
        idempotency_key: str | None = None,
        as_of_date: date | None = None,
    ) -> Sale:
        """Create a sale, deduct non-expired FEFO batches, and record COGS & profit."""
        if idempotency_key:
            existing = SaleRepository.get_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing is not None:
                return existing

        ref_date = as_of_date or datetime.now(UTC).date()

        # Consolidate duplicate product lines while preserving insertion order
        requested_by_product: dict[uuid.UUID, int] = {}
        for item in payload.items:
            requested_by_product[item.product_id] = (
                requested_by_product.get(item.product_id, 0) + item.quantity
            )

        sale = Sale(
            shop_id=shop_id,
            sale_number=cls._generate_sale_number(),
            status="completed",
            payment_method=payload.payment_method.strip().lower(),
            total_revenue=Decimal("0.00"),
            total_cogs=Decimal("0.00"),
            gross_profit=Decimal("0.00"),
            idempotency_key=idempotency_key,
            notes=payload.notes,
            created_by=actor_user_id,
        )
        db.add(sale)
        db.flush()

        total_revenue = Decimal("0.00")
        total_cogs = Decimal("0.00")

        for product_id, qty_needed in requested_by_product.items():
            product = CatalogRepository.get_product(db, shop_id=shop_id, product_id=product_id)
            if product is None or not product.is_active:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Active product {product_id} not found.",
                )

            batches = InventoryRepository.get_sellable_batches_for_update(
                db,
                shop_id=shop_id,
                product_id=product_id,
                as_of_date=ref_date,
            )
            available = sum(b.remaining_quantity for b in batches)
            if available < qty_needed:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Insufficient non-expired stock for '{product.name}': "
                        f"available {available}, requested {qty_needed}."
                    ),
                )

            remaining = qty_needed
            for batch in batches:
                if remaining == 0:
                    break
                take = min(batch.remaining_quantity, remaining)
                batch.remaining_quantity -= take
                remaining -= take
                db.add(batch)

                line_revenue = (product.selling_price * take).quantize(Decimal("0.01"))
                line_cogs = (batch.unit_cost * take).quantize(Decimal("0.01"))
                total_revenue += line_revenue
                total_cogs += line_cogs

                sale_item = SaleItem(
                    shop_id=shop_id,
                    sale_id=sale.id,
                    product_id=product.id,
                    batch_id=batch.id,
                    quantity=take,
                    unit_selling_price=product.selling_price,
                    unit_cost_price=batch.unit_cost,
                    line_revenue=line_revenue,
                    line_cogs=line_cogs,
                )
                db.add(sale_item)

                movement = StockMovement(
                    shop_id=shop_id,
                    product_id=product.id,
                    batch_id=batch.id,
                    movement_type="sale_out",
                    quantity_delta=-take,
                    unit_cost=batch.unit_cost,
                    reference_type="sale",
                    reference_id=sale.id,
                    created_by=actor_user_id,
                )
                db.add(movement)

        sale.total_revenue = total_revenue.quantize(Decimal("0.01"))
        sale.total_cogs = total_cogs.quantize(Decimal("0.01"))
        sale.gross_profit = (sale.total_revenue - sale.total_cogs).quantize(Decimal("0.01"))
        db.add(sale)
        db.commit()

        reloaded = SaleRepository.get_by_id(db, shop_id=shop_id, sale_id=sale.id)
        assert reloaded is not None
        return reloaded

    @staticmethod
    def list_sales(
        db: Session,
        *,
        shop_id: uuid.UUID,
        status_filter: str | None = None,
        limit: int = 100,
    ) -> list[Sale]:
        """List sales for a shop."""
        return SaleRepository.list_sales(
            db,
            shop_id=shop_id,
            status_filter=status_filter,
            limit=limit,
        )

    @staticmethod
    def get_sale(
        db: Session,
        *,
        shop_id: uuid.UUID,
        sale_id: uuid.UUID,
    ) -> Sale:
        """Fetch a single shop sale."""
        sale = SaleRepository.get_by_id(db, shop_id=shop_id, sale_id=sale_id)
        if sale is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found.")
        return sale

    @staticmethod
    def reverse_sale(
        db: Session,
        *,
        shop_id: uuid.UUID,
        sale_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        reason: str | None = None,
    ) -> Sale:
        """Safely reverse a completed sale and restore allocated batch inventory."""
        sale = SaleRepository.get_by_id(
            db,
            shop_id=shop_id,
            sale_id=sale_id,
            for_update=True,
        )
        if sale is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found.")
        if sale.status == "reversed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Sale has already been reversed.",
            )

        for item in sale.items:
            if item.batch_id is not None:
                batch = InventoryRepository.get_batch(
                    db,
                    shop_id=shop_id,
                    batch_id=item.batch_id,
                    for_update=True,
                )
                if batch is not None:
                    batch.remaining_quantity += item.quantity
                    if batch.remaining_quantity > batch.received_quantity:
                        batch.received_quantity = batch.remaining_quantity
                    db.add(batch)

            movement = StockMovement(
                shop_id=shop_id,
                product_id=item.product_id,
                batch_id=item.batch_id,
                movement_type="sale_reversal_in",
                quantity_delta=item.quantity,
                unit_cost=item.unit_cost_price,
                reference_type="sale_reversal",
                reference_id=sale.id,
                notes=reason,
                created_by=actor_user_id,
            )
            db.add(movement)

        sale.status = "reversed"
        sale.reversed_at = datetime.now(UTC)
        sale.reversed_by = actor_user_id
        db.add(sale)
        db.commit()

        reloaded = SaleRepository.get_by_id(db, shop_id=shop_id, sale_id=sale.id)
        assert reloaded is not None
        return reloaded

    @staticmethod
    def get_sales_summary(
        db: Session,
        *,
        shop_id: uuid.UUID,
        as_of_date: date | None = None,
    ) -> SalesSummaryResponse:
        """Compute daily and monthly completed sales, COGS, and gross profit."""
        ref_date = as_of_date or datetime.now(UTC).date()
        day_start = datetime(ref_date.year, ref_date.month, ref_date.day, tzinfo=UTC)
        day_end = day_start + timedelta(days=1)

        month_start_date = date(ref_date.year, ref_date.month, 1)
        if ref_date.month == 12:
            next_month_date = date(ref_date.year + 1, 1, 1)
        else:
            next_month_date = date(ref_date.year, ref_date.month + 1, 1)
        month_start_dt = datetime(
            month_start_date.year,
            month_start_date.month,
            month_start_date.day,
            tzinfo=UTC,
        )
        month_end_dt = datetime(
            next_month_date.year,
            next_month_date.month,
            next_month_date.day,
            tzinfo=UTC,
        )

        d_count, d_rev, d_cogs, d_gp = SaleRepository.get_completed_totals(
            db,
            shop_id=shop_id,
            start_dt=day_start,
            end_dt=day_end,
        )
        m_count, m_rev, m_cogs, m_gp = SaleRepository.get_completed_totals(
            db,
            shop_id=shop_id,
            start_dt=month_start_dt,
            end_dt=month_end_dt,
        )

        return SalesSummaryResponse(
            as_of_date=ref_date,
            daily=PeriodSalesMetrics(
                period_start=ref_date,
                period_end=ref_date,
                sale_count=d_count,
                total_revenue=d_rev,
                total_cogs=d_cogs,
                gross_profit=d_gp,
            ),
            monthly=PeriodSalesMetrics(
                period_start=month_start_date,
                period_end=next_month_date - timedelta(days=1),
                sale_count=m_count,
                total_revenue=m_rev,
                total_cogs=m_cogs,
                gross_profit=m_gp,
            ),
        )
