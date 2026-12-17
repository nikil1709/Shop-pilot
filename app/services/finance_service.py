"""Service layer for expenses, purchasing budgets, finance summaries, and dashboard KPIs."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.finance import Budget, Expense
from app.repositories.finance_repository import FinanceRepository
from app.repositories.sales_repository import SaleRepository
from app.schemas.finance import (
    BudgetResponse,
    BudgetUpsert,
    DashboardInventoryKPIs,
    DashboardResponse,
    ExpenseCreate,
    FinanceSummaryResponse,
)
from app.schemas.inventory import InventoryBatchResponse
from app.schemas.sales import SaleResponse
from app.services.inventory_service import InventoryService
from app.services.sales_service import SalesService


class FinanceService:
    """Financial calculations enforcing strict separation of profit, cash reserve, and budget."""

    @staticmethod
    def compute_spendable_budget(
        total_budget: Decimal,
        minimum_cash_reserve: Decimal,
        allocated_amount: Decimal = Decimal("0.00"),
    ) -> Decimal:
        """Compute spendable procurement cash after preserving minimum cash reserve."""
        raw = total_budget - minimum_cash_reserve - allocated_amount
        return max(Decimal("0.00"), raw.quantize(Decimal("0.01")))

    @classmethod
    def _budget_response(cls, budget: Budget) -> BudgetResponse:
        spendable = cls.compute_spendable_budget(
            budget.total_budget,
            budget.minimum_cash_reserve,
            budget.allocated_amount,
        )
        return BudgetResponse(
            id=budget.id,
            shop_id=budget.shop_id,
            period_start=budget.period_start,
            period_end=budget.period_end,
            total_budget=budget.total_budget,
            minimum_cash_reserve=budget.minimum_cash_reserve,
            allocated_amount=budget.allocated_amount,
            spendable_procurement_budget=spendable,
            is_active=budget.is_active,
            created_at=budget.created_at,
            updated_at=budget.updated_at,
        )

    @staticmethod
    def record_expense(
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: ExpenseCreate,
        idempotency_key: str | None = None,
    ) -> Expense:
        """Record an operating expense with optional idempotency replay."""
        if idempotency_key:
            existing = FinanceRepository.get_expense_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing is not None:
                return existing

        expense = Expense(
            shop_id=shop_id,
            category=payload.category.strip().lower(),
            description=payload.description.strip(),
            amount=payload.amount.quantize(Decimal("0.01")),
            expense_date=payload.expense_date,
            idempotency_key=idempotency_key,
            created_by=actor_user_id,
        )
        db.add(expense)
        db.commit()
        db.refresh(expense)
        return expense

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
        """List shop operating expenses."""
        return FinanceRepository.list_expenses(
            db,
            shop_id=shop_id,
            start_date=start_date,
            end_date=end_date,
            category=category,
            limit=limit,
        )

    @classmethod
    def upsert_budget(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: BudgetUpsert,
    ) -> BudgetResponse:
        """Activate a new purchasing budget and minimum cash reserve for the shop."""
        FinanceRepository.deactivate_active_budgets(db, shop_id=shop_id)
        budget = Budget(
            shop_id=shop_id,
            period_start=payload.period_start,
            period_end=payload.period_end,
            total_budget=payload.total_budget.quantize(Decimal("0.01")),
            minimum_cash_reserve=payload.minimum_cash_reserve.quantize(Decimal("0.01")),
            allocated_amount=Decimal("0.00"),
            is_active=True,
        )
        db.add(budget)
        db.commit()
        db.refresh(budget)
        return cls._budget_response(budget)

    @classmethod
    def get_active_budget(cls, db: Session, *, shop_id: uuid.UUID) -> BudgetResponse:
        """Return the active budget configuration for a shop."""
        budget = FinanceRepository.get_active_budget(db, shop_id=shop_id)
        if budget is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No active budget configured for this shop.",
            )
        return cls._budget_response(budget)

    @classmethod
    def get_finance_summary(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        period_start: date | None = None,
        period_end: date | None = None,
        as_of_date: date | None = None,
        expiring_within_days: int = 7,
    ) -> FinanceSummaryResponse:
        """Compute verified revenue, COGS, profit, cash reserve, spendable budget, and warnings."""
        ref_date = as_of_date or datetime.now(UTC).date()
        resolved_start = period_start or date(ref_date.year, ref_date.month, 1)
        resolved_end = period_end or ref_date

        if resolved_end < resolved_start:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="period_end must be on or after period_start.",
            )

        start_dt = datetime(
            resolved_start.year,
            resolved_start.month,
            resolved_start.day,
            tzinfo=UTC,
        )
        end_exclusive = resolved_end + timedelta(days=1)
        end_dt = datetime(
            end_exclusive.year,
            end_exclusive.month,
            end_exclusive.day,
            tzinfo=UTC,
        )

        _sale_count, revenue, cogs, gross_profit = SaleRepository.get_completed_totals(
            db,
            shop_id=shop_id,
            start_dt=start_dt,
            end_dt=end_dt,
        )
        operating_expenses = FinanceRepository.sum_expenses(
            db,
            shop_id=shop_id,
            start_date=resolved_start,
            end_date=resolved_end,
        )
        estimated_net_profit = (gross_profit - operating_expenses).quantize(Decimal("0.01"))

        budget = FinanceRepository.get_active_budget(db, shop_id=shop_id)
        warnings: list[str] = []
        if budget is None:
            budget_configured = False
            total_budget = Decimal("0.00")
            minimum_cash_reserve = Decimal("0.00")
            allocated_budget = Decimal("0.00")
            spendable = Decimal("0.00")
            warnings.append("No active purchasing budget configured for this shop.")
        else:
            budget_configured = True
            total_budget = budget.total_budget
            minimum_cash_reserve = budget.minimum_cash_reserve
            allocated_budget = budget.allocated_amount
            spendable = cls.compute_spendable_budget(
                total_budget,
                minimum_cash_reserve,
                allocated_budget,
            )
            if total_budget < minimum_cash_reserve:
                warnings.append(
                    f"Total budget ({total_budget}) is below minimum cash reserve "
                    f"({minimum_cash_reserve}); spendable procurement budget is 0.00."
                )
            elif spendable == Decimal("0.00"):
                warnings.append(
                    "Spendable procurement budget is 0.00 after cash reserve and allocations."
                )

        if estimated_net_profit < Decimal("0.00"):
            warnings.append(
                f"Operating expenses ({operating_expenses}) exceed gross profit "
                f"({gross_profit}), resulting in an estimated net loss of {estimated_net_profit}."
            )

        inventory_overview = InventoryService.get_inventory_overview(
            db,
            shop_id=shop_id,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
        )
        for prod in inventory_overview.products:
            if prod.expired_stock > 0:
                warnings.append(
                    f"{prod.name} has {prod.expired_stock} expired units "
                    "excluded from saleable stock."
                )
            if prod.expiring_soon_stock > 0:
                warnings.append(
                    f"{prod.name} has {prod.expiring_soon_stock} units expiring within "
                    f"{expiring_within_days} days."
                )
            if prod.needs_reorder:
                warnings.append(
                    f"{prod.name} is low on stock ({prod.sellable_stock} sellable vs "
                    f"reorder threshold {prod.reorder_threshold})."
                )

        return FinanceSummaryResponse(
            period_start=resolved_start,
            period_end=resolved_end,
            revenue=revenue,
            cogs=cogs,
            gross_profit=gross_profit,
            operating_expenses=operating_expenses,
            estimated_net_profit=estimated_net_profit,
            budget_configured=budget_configured,
            total_budget=total_budget,
            minimum_cash_reserve=minimum_cash_reserve,
            allocated_budget=allocated_budget,
            spendable_procurement_budget=spendable,
            warnings=warnings,
        )

    @classmethod
    def get_dashboard(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        as_of_date: date | None = None,
        expiring_within_days: int = 7,
    ) -> DashboardResponse:
        """Assemble unified KPIs, alerts, and recent sales for the shop dashboard."""
        ref_date = as_of_date or datetime.now(UTC).date()
        soon_cutoff = ref_date + timedelta(days=expiring_within_days)

        finance_summary = cls.get_finance_summary(
            db,
            shop_id=shop_id,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
        )
        sales_summary = SalesService.get_sales_summary(db, shop_id=shop_id, as_of_date=ref_date)
        inventory_overview = InventoryService.get_inventory_overview(
            db,
            shop_id=shop_id,
            as_of_date=ref_date,
            expiring_within_days=expiring_within_days,
        )

        low_stock_products = [p for p in inventory_overview.products if p.needs_reorder]
        expiring_soon_batches: list[InventoryBatchResponse] = []
        expired_batches_count = 0
        total_inventory_cost_value = Decimal("0.00")

        for prod in inventory_overview.products:
            for batch in prod.batches:
                if batch.is_expired:
                    expired_batches_count += 1
                    continue
                total_inventory_cost_value += (batch.unit_cost * batch.remaining_quantity).quantize(
                    Decimal("0.01")
                )
                if batch.expiry_date is not None and batch.expiry_date <= soon_cutoff:
                    expiring_soon_batches.append(batch)

        recent_sales = SalesService.list_sales(db, shop_id=shop_id, limit=5)
        pending_plans = FinanceRepository.count_pending_action_plans(db, shop_id=shop_id)

        return DashboardResponse(
            as_of_date=ref_date,
            finance_summary=finance_summary,
            today_sales=sales_summary.daily,
            inventory_kpis=DashboardInventoryKPIs(
                active_products_count=len(inventory_overview.products),
                low_stock_products_count=len(low_stock_products),
                expiring_soon_products_count=sum(
                    1 for p in inventory_overview.products if p.expiring_soon_stock > 0
                ),
                expired_batches_count=expired_batches_count,
                total_inventory_cost_value=total_inventory_cost_value.quantize(Decimal("0.01")),
            ),
            low_stock_products=low_stock_products,
            expiring_soon_batches=expiring_soon_batches,
            recent_sales=[SaleResponse.model_validate(s) for s in recent_sales],
            pending_action_plans_count=pending_plans,
        )
