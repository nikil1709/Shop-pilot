"""Service layer orchestrating LangGraph runs and persisting audit artifacts."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.agents.llm_provider import LLMExplanationProvider
from app.agents.workflow import AgentCallable, run_multi_agent_analysis
from app.core.config import Settings
from app.models.ai import (
    ActionPlan,
    ActionPlanItem,
    AgentFinding,
    AgentRun,
    Recommendation,
)
from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.agents import (
    ActionPlanResponse,
    AgentFindingContract,
    AgentFindingResponse,
    AgentRunResponse,
    RecommendationResponse,
)
from app.services.snapshot_service import SnapshotService


class AnalysisService:
    """Executes multi-agent analysis runs and persists findings, plans, and state transitions."""

    @staticmethod
    def _assemble_run_response(
        db: Session,
        *,
        shop_id: uuid.UUID,
        run: AgentRun,
    ) -> AgentRunResponse:
        findings = AnalysisRepository.list_findings_for_run(db, shop_id=shop_id, run_id=run.id)
        recs = AnalysisRepository.list_recommendations_for_run(db, shop_id=shop_id, run_id=run.id)
        plan = AnalysisRepository.get_action_plan_for_run(db, shop_id=shop_id, run_id=run.id)
        return AgentRunResponse(
            id=run.id,
            shop_id=run.shop_id,
            status=run.status,
            snapshot_hash=run.snapshot_hash,
            trigger_source=run.trigger_source,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error_summary=run.error_summary,
            findings=[AgentFindingResponse.model_validate(f) for f in findings],
            recommendations=[RecommendationResponse.model_validate(r) for r in recs],
            action_plan=ActionPlanResponse.model_validate(plan) if plan else None,
            created_at=run.created_at,
        )

    @classmethod
    def run_analysis(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        settings: Settings,
        explanation_provider: LLMExplanationProvider | None = None,
        node_overrides: dict[str, AgentCallable] | None = None,
        trigger_source: str = "manual",
    ) -> AgentRunResponse:
        """Load a consistent snapshot, execute LangGraph workflow, and save draft ActionPlan."""
        snapshot = SnapshotService.build_snapshot(db, shop_id=shop_id)

        run = AgentRun(
            shop_id=shop_id,
            status="running",
            snapshot_hash=snapshot.snapshot_hash,
            trigger_source=trigger_source,
            started_at=datetime.now(UTC),
            requested_by=actor_user_id,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        try:
            final_state = run_multi_agent_analysis(
                snapshot,
                explanation_provider=explanation_provider,
                timeout_seconds=settings.agent_timeout_seconds,
                max_retries=settings.agent_max_retries,
                node_overrides=node_overrides,
            )

            ordered_findings: list[AgentFindingContract] = [
                f
                for f in (
                    final_state.get("inventory_finding"),
                    final_state.get("finance_finding"),
                    final_state.get("demand_finding"),
                    final_state.get("procurement_finding"),
                    final_state.get("marketing_finding"),
                    final_state.get("central_manager_finding"),
                )
                if f is not None
            ]

            for finding in ordered_findings:
                payload_with_signals = {
                    **finding.structured_payload,
                    "signals": [s.model_dump(mode="json") for s in finding.signals],
                }
                db.add(
                    AgentFinding(
                        shop_id=shop_id,
                        agent_run_id=run.id,
                        agent_name=finding.agent_name,
                        status=finding.status,
                        summary=finding.summary,
                        structured_payload=payload_with_signals,
                        evidence=[e.model_dump(mode="json") for e in finding.evidence],
                        confidence=finding.confidence,
                        uncertainty_notes=finding.uncertainty_notes,
                        missing_data=finding.missing_data,
                    )
                )

            for rec in final_state.get("recommendations", []):
                db.add(
                    Recommendation(
                        shop_id=shop_id,
                        agent_run_id=run.id,
                        product_id=rec.product_id,
                        agent_name=rec.agent_name,
                        action_type=rec.action_type,
                        title=rec.title,
                        rationale=rec.rationale,
                        supporting_facts=[f.model_dump(mode="json") for f in rec.supporting_facts],
                        estimated_effect=rec.estimated_effect,
                        confidence=rec.confidence,
                        uncertainty_notes=rec.uncertainty_notes,
                        missing_data=rec.missing_data,
                        approval_required=rec.approval_required,
                    )
                )

            draft = final_state["action_plan_draft"]
            plan = ActionPlan(
                shop_id=shop_id,
                agent_run_id=run.id,
                status="pending_approval",
                total_proposed_spend=draft.total_proposed_spend,
                feasible_spend=draft.feasible_spend,
                remaining_cash=draft.remaining_cash,
                narrative_summary=draft.narrative_summary,
                optimizer_metadata=draft.optimizer_metadata,
            )
            db.add(plan)
            db.flush()

            for item in draft.items:
                db.add(
                    ActionPlanItem(
                        shop_id=shop_id,
                        action_plan_id=plan.id,
                        product_id=item.product_id,
                        supplier_id=item.supplier_id,
                        action_type=item.action_type,
                        recommended_qty=item.recommended_qty,
                        unit_price=item.unit_price,
                        line_cost=item.line_cost,
                        priority_reason=item.priority_reason,
                        status="pending",
                    )
                )

            errors = final_state.get("errors", [])
            has_failed_agent = any(f.status == "failed" for f in ordered_findings)
            run.status = "partial_failure" if has_failed_agent else "completed"
            run.completed_at = datetime.now(UTC)
            run.error_summary = "; ".join(errors) if errors else None
            db.add(run)
            db.commit()
        except Exception as exc:
            db.rollback()
            run.status = "failed"
            run.completed_at = datetime.now(UTC)
            run.error_summary = str(exc)
            db.add(run)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Multi-agent analysis failed.",
            ) from exc

        return cls._assemble_run_response(db, shop_id=shop_id, run=run)

    @classmethod
    def get_analysis(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> AgentRunResponse:
        """Fetch an analysis run and all associated outputs."""
        run = AnalysisRepository.get_run(db, shop_id=shop_id, run_id=run_id)
        if run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Analysis run not found.",
            )
        return cls._assemble_run_response(db, shop_id=shop_id, run=run)

    @classmethod
    def list_analyses(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        limit: int = 50,
    ) -> list[AgentRunResponse]:
        """List analysis runs for a shop."""
        runs = AnalysisRepository.list_runs(db, shop_id=shop_id, limit=limit)
        return [cls._assemble_run_response(db, shop_id=shop_id, run=r) for r in runs]
