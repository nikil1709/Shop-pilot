"""Operating expense and purchasing budget ORM models."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Expense(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Non-COGS shop operating expense (rent, electricity, wages, etc.)."""

    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        CheckConstraint("amount > 0", name="positive_expense_amount"),
    )

    category: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class Budget(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Purchasing budget and mandatory cash reserve for a shop period."""

    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("total_budget >= 0", name="non_negative_total_budget"),
        CheckConstraint("minimum_cash_reserve >= 0", name="non_negative_cash_reserve"),
        CheckConstraint("allocated_amount >= 0", name="non_negative_allocated_amount"),
        CheckConstraint("period_end >= period_start", name="valid_budget_period"),
    )

    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    minimum_cash_reserve: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
