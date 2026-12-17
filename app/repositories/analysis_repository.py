"""Repository layer for agent runs, findings, recommendations, and action plans."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.ai import (
    ActionPlan,
    AgentFinding,
    AgentRun,
    ApprovalEvent,
    Recommendation,
)


class AnalysisRepository:
    """Shop-scoped persistence for multi-agent analysis runs and outputs."""

    @staticmethod
    def get_run(db: Session, *, shop_id: uuid.UUID, run_id: uuid.UUID) -> AgentRun | None:
        """Fetch an AgentRun scoped to shop_id."""
        stmt = select(AgentRun).where(AgentRun.shop_id == shop_id, AgentRun.id == run_id)
        return db.scalar(stmt)

    @staticmethod
    def list_runs(
        db: Session,
        *,
        shop_id: uuid.UUID,
        limit: int = 50,
    ) -> list[AgentRun]:
        """List AgentRun records for a shop newest first."""
        stmt = (
            select(AgentRun)
            .where(AgentRun.shop_id == shop_id)
            .order_by(AgentRun.created_at.desc())
            .limit(limit)
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def list_findings_for_run(
        db: Session,
        *,
        shop_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> list[AgentFinding]:
        """Fetch findings belonging to an analysis run."""
        stmt = (
            select(AgentFinding)
            .where(AgentFinding.shop_id == shop_id, AgentFinding.agent_run_id == run_id)
            .order_by(AgentFinding.created_at.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def list_recommendations_for_run(
        db: Session,
        *,
        shop_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> list[Recommendation]:
        """Fetch recommendations belonging to an analysis run."""
        stmt = (
            select(Recommendation)
            .where(Recommendation.shop_id == shop_id, Recommendation.agent_run_id == run_id)
            .order_by(Recommendation.created_at.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_action_plan_for_run(
        db: Session,
        *,
        shop_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> ActionPlan | None:
        """Fetch the action plan and its items for an analysis run."""
        stmt = (
            select(ActionPlan)
            .options(selectinload(ActionPlan.items))
            .where(ActionPlan.shop_id == shop_id, ActionPlan.agent_run_id == run_id)
        )
        return db.scalar(stmt)

    @staticmethod
    def list_recommendations(
        db: Session,
        *,
        shop_id: uuid.UUID,
        agent_run_id: uuid.UUID | None = None,
        limit: int = 100,
    ) -> list[Recommendation]:
        """List explainable recommendations for a shop."""
        stmt = select(Recommendation).where(Recommendation.shop_id == shop_id)
        if agent_run_id is not None:
            stmt = stmt.where(Recommendation.agent_run_id == agent_run_id)
        stmt = stmt.order_by(Recommendation.created_at.desc()).limit(limit)
        return list(db.scalars(stmt).all())

    @staticmethod
    def list_action_plans(
        db: Session,
        *,
        shop_id: uuid.UUID,
        limit: int = 50,
    ) -> list[ActionPlan]:
        """List action plans for a shop newest first."""
        stmt = (
            select(ActionPlan)
            .options(selectinload(ActionPlan.items))
            .where(ActionPlan.shop_id == shop_id)
            .order_by(ActionPlan.created_at.desc())
            .limit(limit)
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_action_plan(
        db: Session,
        *,
        shop_id: uuid.UUID,
        plan_id: uuid.UUID,
        for_update: bool = False,
    ) -> ActionPlan | None:
        """Fetch a single action plan with items scoped to shop_id."""
        stmt = (
            select(ActionPlan)
            .options(selectinload(ActionPlan.items))
            .where(ActionPlan.shop_id == shop_id, ActionPlan.id == plan_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return db.scalar(stmt)

    @staticmethod
    def get_approval_by_idempotency_key(
        db: Session,
        *,
        shop_id: uuid.UUID,
        idempotency_key: str,
    ) -> ApprovalEvent | None:
        """Fetch an approval event matching an idempotency key."""
        stmt = select(ApprovalEvent).where(
            ApprovalEvent.shop_id == shop_id,
            ApprovalEvent.idempotency_key == idempotency_key,
        )
        return db.scalar(stmt)
