"""Repository layer for sales and sale line items."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.sales import Sale, SaleItem


class SaleRepository:
    """Shop-scoped queries for sales transactions and summaries."""

    @staticmethod
    def get_by_idempotency_key(
        db: Session,
        *,
        shop_id: uuid.UUID,
        idempotency_key: str,
    ) -> Sale | None:
        """Fetch an existing sale matching an idempotency key."""
        stmt = (
            select(Sale)
            .options(selectinload(Sale.items))
            .where(Sale.shop_id == shop_id, Sale.idempotency_key == idempotency_key)
        )
        return db.scalar(stmt)

    @staticmethod
    def get_by_id(
        db: Session,
        *,
        shop_id: uuid.UUID,
        sale_id: uuid.UUID,
        for_update: bool = False,
    ) -> Sale | None:
        """Fetch a single sale with items scoped to shop_id."""
        stmt = (
            select(Sale)
            .options(selectinload(Sale.items))
            .where(Sale.shop_id == shop_id, Sale.id == sale_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    @staticmethod
    def list_sales(
        db: Session,
        *,
        shop_id: uuid.UUID,
        status_filter: str | None = None,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        limit: int = 100,
    ) -> list[Sale]:
        """List sales for a shop ordered newest first."""
        stmt = select(Sale).options(selectinload(Sale.items)).where(Sale.shop_id == shop_id)
        if status_filter:
            stmt = stmt.where(Sale.status == status_filter)
        if start_dt is not None:
            stmt = stmt.where(Sale.created_at >= start_dt)
        if end_dt is not None:
            stmt = stmt.where(Sale.created_at < end_dt)
        stmt = stmt.order_by(Sale.created_at.desc()).limit(limit)
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_completed_totals(
        db: Session,
        *,
        shop_id: uuid.UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> tuple[int, Decimal, Decimal, Decimal]:
        """Aggregate completed sale count, revenue, COGS, and gross profit."""
        stmt = select(
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.total_revenue), Decimal("0.00")),
            func.coalesce(func.sum(Sale.total_cogs), Decimal("0.00")),
            func.coalesce(func.sum(Sale.gross_profit), Decimal("0.00")),
        ).where(
            Sale.shop_id == shop_id,
            Sale.status == "completed",
            Sale.created_at >= start_dt,
            Sale.created_at < end_dt,
        )
        row = db.execute(stmt).one()
        return (
            int(row[0]),
            Decimal(row[1]).quantize(Decimal("0.01")),
            Decimal(row[2]).quantize(Decimal("0.01")),
            Decimal(row[3]).quantize(Decimal("0.01")),
        )

    @staticmethod
    def get_product_sales_history(
        db: Session,
        *,
        shop_id: uuid.UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict[uuid.UUID, tuple[int, Decimal, Decimal, int]]:
        """Aggregate units sold, revenue, COGS, and active sale days per product_id."""
        stmt = (
            select(
                SaleItem.product_id,
                func.coalesce(func.sum(SaleItem.quantity), 0),
                func.coalesce(func.sum(SaleItem.line_revenue), Decimal("0.00")),
                func.coalesce(func.sum(SaleItem.line_cogs), Decimal("0.00")),
                func.count(func.distinct(func.date(Sale.created_at))),
            )
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(
                Sale.shop_id == shop_id,
                Sale.status == "completed",
                Sale.created_at >= start_dt,
                Sale.created_at < end_dt,
            )
            .group_by(SaleItem.product_id)
        )
        result: dict[uuid.UUID, tuple[int, Decimal, Decimal, int]] = {}
        for row in db.execute(stmt).all():
            result[row[0]] = (
                int(row[1]),
                Decimal(row[2]).quantize(Decimal("0.01")),
                Decimal(row[3]).quantize(Decimal("0.01")),
                int(row[4]),
            )
        return result
