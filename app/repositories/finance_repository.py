"""Repository layer for operating expenses, purchasing budgets, and dashboard counts."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.ai import ActionPlan
from app.models.finance import Budget, Expense


class FinanceRepository:
    """Shop-scoped queries for expenses and budgets."""

    @staticmethod
    def get_expense_by_idempotency_key(
        db: Session,
        *,
        shop_id: uuid.UUID,
        idempotency_key: str,
    ) -> Expense | None:
        """Fetch an expense matching an idempotency key within a shop."""
        stmt = select(Expense).where(
            Expense.shop_id == shop_id,
            Expense.idempotency_key == idempotency_key,
        )
        return db.scalar(stmt)

    @staticmethod
    def list_expenses(
        db: Session,
        *,
        shop_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
        limit: int = 100,
    ) -> list[Expense]:
        """List shop operating expenses ordered newest first."""
        stmt = select(Expense).where(Expense.shop_id == shop_id)
        if start_date is not None:
            stmt = stmt.where(Expense.expense_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(Expense.expense_date <= end_date)
        if category:
            stmt = stmt.where(Expense.category == category)
        stmt = stmt.order_by(Expense.expense_date.desc(), Expense.created_at.desc()).limit(limit)
        return list(db.scalars(stmt).all())

    @staticmethod
    def sum_expenses(
        db: Session,
        *,
        shop_id: uuid.UUID,
        start_date: date,
        end_date: date,
    ) -> Decimal:
        """Sum operating expenses within an inclusive date range."""
        stmt = select(func.coalesce(func.sum(Expense.amount), Decimal("0.00"))).where(
            Expense.shop_id == shop_id,
            Expense.expense_date >= start_date,
            Expense.expense_date <= end_date,
        )
        total = db.scalar(stmt) or Decimal("0.00")
        return Decimal(total).quantize(Decimal("0.01"))

    @staticmethod
    def get_active_budget(
        db: Session,
        *,
        shop_id: uuid.UUID,
        for_update: bool = False,
    ) -> Budget | None:
        """Fetch the active budget for a shop."""
        stmt = (
            select(Budget)
            .where(Budget.shop_id == shop_id, Budget.is_active.is_(True))
            .order_by(Budget.updated_at.desc())
        )
        if for_update:
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    @staticmethod
    def deactivate_active_budgets(db: Session, *, shop_id: uuid.UUID) -> None:
        """Mark existing active budgets as inactive before activating a new one."""
        stmt = (
            update(Budget)
            .where(Budget.shop_id == shop_id, Budget.is_active.is_(True))
            .values(is_active=False)
        )
        db.execute(stmt)

    @staticmethod
    def count_pending_action_plans(db: Session, *, shop_id: uuid.UUID) -> int:
        """Count action plans awaiting owner review."""
        stmt = select(func.count(ActionPlan.id)).where(
            ActionPlan.shop_id == shop_id,
            ActionPlan.status.in_(["pending_approval", "partially_approved"]),
        )
        return int(db.scalar(stmt) or 0)
