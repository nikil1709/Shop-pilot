"""FastAPI router for expenses, budgets, finance summaries, and dashboard KPIs."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.finance import (
    BudgetResponse,
    BudgetUpsert,
    DashboardResponse,
    ExpenseCreate,
    ExpenseResponse,
    FinanceSummaryResponse,
)
from app.services.finance_service import FinanceService

router = APIRouter(prefix="/shops/{shop_id}", tags=["finance"])


@router.post("/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def record_expense(
    payload: ExpenseCreate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ExpenseResponse:
    """Record a shop operating expense."""
    expense = FinanceService.record_expense(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    return ExpenseResponse.model_validate(expense)


@router.get("/expenses", response_model=list[ExpenseResponse])
def list_expenses(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[ExpenseResponse]:
    """List shop operating expenses."""
    expenses = FinanceService.list_expenses(
        db,
        shop_id=ctx.shop.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        limit=limit,
    )
    return [ExpenseResponse.model_validate(e) for e in expenses]


@router.put("/budget", response_model=BudgetResponse)
def upsert_budget(
    payload: BudgetUpsert,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> BudgetResponse:
    """Configure active purchasing budget and minimum cash reserve."""
    return FinanceService.upsert_budget(db, shop_id=ctx.shop.id, payload=payload)


@router.get("/budget", response_model=BudgetResponse)
def get_active_budget(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
) -> BudgetResponse:
    """Fetch the active purchasing budget and spendable balance."""
    return FinanceService.get_active_budget(db, shop_id=ctx.shop.id)


@router.get("/finance/summary", response_model=FinanceSummaryResponse)
def get_finance_summary(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    period_start: Annotated[date | None, Query()] = None,
    period_end: Annotated[date | None, Query()] = None,
    as_of_date: Annotated[date | None, Query()] = None,
    expiring_within_days: Annotated[int, Query(ge=0, le=365)] = 7,
) -> FinanceSummaryResponse:
    """Return separated revenue, COGS, profit, cash reserve, spendable budget, and warnings."""
    return FinanceService.get_finance_summary(
        db,
        shop_id=ctx.shop.id,
        period_start=period_start,
        period_end=period_end,
        as_of_date=as_of_date,
        expiring_within_days=expiring_within_days,
    )


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    as_of_date: Annotated[date | None, Query()] = None,
    expiring_within_days: Annotated[int, Query(ge=0, le=365)] = 7,
) -> DashboardResponse:
    """Return unified dashboard KPIs, alerts, and recent activity."""
    return FinanceService.get_dashboard(
        db,
        shop_id=ctx.shop.id,
        as_of_date=as_of_date,
        expiring_within_days=expiring_within_days,
    )
