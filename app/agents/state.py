"""Reducer-safe LangGraph state schema for the 6-agent business analysis pipeline."""

import operator
from typing import Annotated, TypedDict

from app.schemas.agents import (
    ActionPlanDraft,
    AgentFindingContract,
    BusinessSnapshot,
    ExplainableRecommendationContract,
    ProcurementOptimizationResult,
)
from app.services.analytics_service import AnalyticsReport


class AgentGraphState(TypedDict, total=False):
    """Shared graph state with disjoint keys for concurrent nodes."""

    snapshot: BusinessSnapshot
    analytics: AnalyticsReport

    # Stage 1 (concurrent)
    inventory_finding: AgentFindingContract
    finance_finding: AgentFindingContract
    demand_finding: AgentFindingContract

    # Stage 2 (concurrent, reads Stage 1)
    procurement_finding: AgentFindingContract
    marketing_finding: AgentFindingContract

    # Stage 3-5 (sequential synthesis, deterministic optimization, narration)
    central_manager_finding: AgentFindingContract
    optimization_result: ProcurementOptimizationResult
    recommendations: list[ExplainableRecommendationContract]
    action_plan_draft: ActionPlanDraft
    narrative_summary: str

    # Append-only error log across concurrent nodes
    errors: Annotated[list[str], operator.add]
