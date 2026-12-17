"""Service layer for explainable recommendations and owner-approved plan execution."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.ai import ActionPlan, ActionPlanItem, ApprovalEvent, Recommendation
from app.models.inventory import InventoryBatch, StockMovement
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.finance_repository import FinanceRepository
from app.schemas.agents import (
    ActionPlanApprovalRequest,
    ActionPlanRejectRequest,
    ActionPlanResponse,
)
from app.services.finance_service import FinanceService


class ApprovalService:
    """Enforces human-in-the-loop approval before executing any purchasing action."""

    @staticmethod
    def list_recommendations(
        db: Session,
        *,
        shop_id: uuid.UUID,
        agent_run_id: uuid.UUID | None = None,
        limit: int = 100,
    ) -> list[Recommendation]:
        """List shop-scoped explainable recommendations."""
        return AnalysisRepository.list_recommendations(
            db,
            shop_id=shop_id,
            agent_run_id=agent_run_id,
            limit=limit,
        )

    @staticmethod
    def list_action_plans(
        db: Session,
        *,
        shop_id: uuid.UUID,
        limit: int = 50,
    ) -> list[ActionPlan]:
        """List action plans for a shop."""
        return AnalysisRepository.list_action_plans(db, shop_id=shop_id, limit=limit)

    @staticmethod
    def get_action_plan(
        db: Session,
        *,
        shop_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> ActionPlan:
        """Fetch an action plan scoped to shop_id."""
        plan = AnalysisRepository.get_action_plan(db, shop_id=shop_id, plan_id=plan_id)
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Action plan not found.",
            )
        return plan

    @staticmethod
    def approve_action_plan(
        db: Session,
        *,
        shop_id: uuid.UUID,
        plan_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: ActionPlanApprovalRequest,
        idempotency_key: str | None = None,
    ) -> ActionPlanResponse:
        """Approve a plan (or selected items), re-verify budget reserve, and execute safely."""
        if idempotency_key:
            existing_event = AnalysisRepository.get_approval_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing_event is not None:
                existing_plan = AnalysisRepository.get_action_plan(
                    db,
                    shop_id=shop_id,
                    plan_id=existing_event.action_plan_id,
                )
                if existing_plan is not None:
                    return ActionPlanResponse.model_validate(existing_plan)

        plan = AnalysisRepository.get_action_plan(
            db,
            shop_id=shop_id,
            plan_id=plan_id,
            for_update=True,
        )
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Action plan not found.",
            )

        if plan.status in ("rejected", "executed", "approved"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Action plan cannot be approved from status '{plan.status}'.",
            )

        items_by_id = {item.id: item for item in plan.items}
        target_items: list[ActionPlanItem]
        if payload.item_ids is not None:
            if not payload.item_ids:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="item_ids cannot be empty when provided.",
                )
            target_items = []
            for req_id in payload.item_ids:
                item = items_by_id.get(req_id)
                if item is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Action plan item {req_id} not found.",
                    )
                if item.status != "pending":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Action plan item {req_id} is already '{item.status}'.",
                    )
                target_items.append(item)
        else:
            target_items = [item for item in plan.items if item.status == "pending"]

        purchase_items = [
            item
            for item in target_items
            if item.action_type == "purchase_order"
            and item.product_id is not None
            and item.recommended_qty > 0
        ]
        total_purchase_cost = sum(
            (item.line_cost for item in purchase_items),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))

        if total_purchase_cost > Decimal("0.00"):
            budget = FinanceRepository.get_active_budget(db, shop_id=shop_id, for_update=True)
            if budget is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Cannot execute approved purchases without an active shop budget.",
                )
            spendable = FinanceService.compute_spendable_budget(
                budget.total_budget,
                budget.minimum_cash_reserve,
                budget.allocated_amount,
            )
            if total_purchase_cost > spendable:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Approved purchase cost ({total_purchase_cost}) exceeds remaining "
                        f"spendable budget ({spendable}) after cash reserve."
                    ),
                )
            budget.allocated_amount = (budget.allocated_amount + total_purchase_cost).quantize(
                Decimal("0.01")
            )
            db.add(budget)

        now = datetime.now(UTC)
        for item in target_items:
            if (
                item.action_type == "purchase_order"
                and item.product_id is not None
                and item.recommended_qty > 0
            ):
                batch_code = f"PO-{str(plan.id)[:6].upper()}-{str(item.id)[:4].upper()}"
                batch = InventoryBatch(
                    shop_id=shop_id,
                    product_id=item.product_id,
                    supplier_id=item.supplier_id,
                    batch_code=batch_code,
                    received_quantity=item.recommended_qty,
                    remaining_quantity=item.recommended_qty,
                    unit_cost=item.unit_price,
                    expiry_date=None,
                    received_at=now,
                )
                db.add(batch)
                db.flush()

                movement = StockMovement(
                    shop_id=shop_id,
                    product_id=item.product_id,
                    batch_id=batch.id,
                    movement_type="purchase_in",
                    quantity_delta=item.recommended_qty,
                    unit_cost=item.unit_price,
                    reference_type="action_plan_execution",
                    reference_id=item.id,
                    notes=f"Executed from approved ActionPlan {plan.id}",
                    created_by=actor_user_id,
                )
                db.add(movement)

                item.status = "executed"
                item.execution_result = {
                    "batch_id": str(batch.id),
                    "batch_code": batch_code,
                    "received_quantity": item.recommended_qty,
                    "line_cost": str(item.line_cost),
                }
            else:
                item.status = "approved"
            db.add(item)

        # Record plan-level audit event (carries idempotency_key when provided)
        db.add(
            ApprovalEvent(
                shop_id=shop_id,
                action_plan_id=plan.id,
                action_plan_item_id=target_items[0].id if len(target_items) == 1 else None,
                actor_user_id=actor_user_id,
                decision="approved",
                reason=payload.reason,
                idempotency_key=idempotency_key,
            )
        )

        remaining_pending = any(item.status == "pending" for item in plan.items)
        if remaining_pending:
            plan.status = "partially_approved"
        elif any(item.status == "executed" for item in plan.items):
            plan.status = "executed"
        else:
            plan.status = "approved"

        db.add(plan)
        db.commit()

        reloaded = AnalysisRepository.get_action_plan(db, shop_id=shop_id, plan_id=plan.id)
        assert reloaded is not None
        return ActionPlanResponse.model_validate(reloaded)

    @staticmethod
    def reject_action_plan(
        db: Session,
        *,
        shop_id: uuid.UUID,
        plan_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: ActionPlanRejectRequest,
        idempotency_key: str | None = None,
    ) -> ActionPlanResponse:
        """Reject an action plan with an immutable owner audit record."""
        if idempotency_key:
            existing_event = AnalysisRepository.get_approval_by_idempotency_key(
                db,
                shop_id=shop_id,
                idempotency_key=idempotency_key,
            )
            if existing_event is not None:
                existing_plan = AnalysisRepository.get_action_plan(
                    db,
                    shop_id=shop_id,
                    plan_id=existing_event.action_plan_id,
                )
                if existing_plan is not None:
                    return ActionPlanResponse.model_validate(existing_plan)

        plan = AnalysisRepository.get_action_plan(
            db,
            shop_id=shop_id,
            plan_id=plan_id,
            for_update=True,
        )
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Action plan not found.",
            )

        if plan.status in ("rejected", "executed", "approved"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Action plan cannot be rejected from status '{plan.status}'.",
            )

        for item in plan.items:
            if item.status == "pending":
                item.status = "rejected"
                db.add(item)

        plan.status = "rejected"
        db.add(plan)
        db.add(
            ApprovalEvent(
                shop_id=shop_id,
                action_plan_id=plan.id,
                action_plan_item_id=None,
                actor_user_id=actor_user_id,
                decision="rejected",
                reason=payload.reason.strip(),
                idempotency_key=idempotency_key,
            )
        )
        db.commit()

        reloaded = AnalysisRepository.get_action_plan(db, shop_id=shop_id, plan_id=plan.id)
        assert reloaded is not None
        return ActionPlanResponse.model_validate(reloaded)
