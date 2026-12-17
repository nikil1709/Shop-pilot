"""FastAPI router for explainable recommendations and action plan approvals."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.agents import (
    ActionPlanApprovalRequest,
    ActionPlanRejectRequest,
    ActionPlanResponse,
    RecommendationResponse,
)
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/shops/{shop_id}", tags=["approvals"])


@router.get("/recommendations", response_model=list[RecommendationResponse])
def list_recommendations(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    agent_run_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[RecommendationResponse]:
    """List explainable AI recommendations for the authorized shop."""
    recs = ApprovalService.list_recommendations(
        db,
        shop_id=ctx.shop.id,
        agent_run_id=agent_run_id,
        limit=limit,
    )
    return [RecommendationResponse.model_validate(r) for r in recs]


@router.get("/action-plans", response_model=list[ActionPlanResponse])
def list_action_plans(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ActionPlanResponse]:
    """List generated action plans for the authorized shop."""
    plans = ApprovalService.list_action_plans(db, shop_id=ctx.shop.id, limit=limit)
    return [ActionPlanResponse.model_validate(p) for p in plans]


@router.get("/action-plans/{plan_id}", response_model=ActionPlanResponse)
def get_action_plan(
    plan_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
) -> ActionPlanResponse:
    """Get a single action plan with line items."""
    plan = ApprovalService.get_action_plan(db, shop_id=ctx.shop.id, plan_id=plan_id)
    return ActionPlanResponse.model_validate(plan)


@router.post("/action-plans/{plan_id}/approve", response_model=ActionPlanResponse)
def approve_action_plan(
    plan_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner",)))],
    db: Annotated[Session, Depends(get_db)],
    payload: ActionPlanApprovalRequest | None = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ActionPlanResponse:
    """Approve an action plan (or selected items) and execute via backend services."""
    return ApprovalService.approve_action_plan(
        db,
        shop_id=ctx.shop.id,
        plan_id=plan_id,
        actor_user_id=ctx.user.user_id,
        payload=payload or ActionPlanApprovalRequest(),
        idempotency_key=idempotency_key,
    )


@router.post("/action-plans/{plan_id}/reject", response_model=ActionPlanResponse)
def reject_action_plan(
    plan_id: uuid.UUID,
    payload: ActionPlanRejectRequest,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner",)))],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ActionPlanResponse:
    """Reject an action plan with an owner audit reason."""
    return ApprovalService.reject_action_plan(
        db,
        shop_id=ctx.shop.id,
        plan_id=plan_id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
