"""LangGraph multi-agent orchestration workflow for ShopPilot AI."""

from collections.abc import Callable

from langgraph.graph import END, START, StateGraph

from app.agents.llm_provider import (
    DeterministicExplanationProvider,
    LLMExplanationProvider,
)
from app.agents.nodes import (
    analyze_demand,
    analyze_finance,
    analyze_inventory,
    analyze_marketing,
    analyze_procurement,
    central_manager_synthesize,
    make_narrate_plan_node,
    optimize_and_validate_node,
    run_with_guard,
)
from app.agents.state import AgentGraphState
from app.schemas.agents import AgentFindingContract, BusinessSnapshot
from app.services.analytics_service import AnalyticsService

AgentCallable = Callable[[AgentGraphState], AgentFindingContract]


def build_shoppilot_graph(
    *,
    explanation_provider: LLMExplanationProvider | None = None,
    timeout_seconds: int = 15,
    max_retries: int = 2,
    node_overrides: dict[str, AgentCallable] | None = None,
):
    """Compile the 6-agent LangGraph DAG with concurrent Stage 1 & Stage 2 execution."""
    overrides = node_overrides or {}
    provider = explanation_provider or DeterministicExplanationProvider()

    def _guarded_node(
        agent_name: str,
        default_fn: AgentCallable,
        output_key: str,
    ) -> Callable[[AgentGraphState], dict[str, object]]:
        fn = overrides.get(agent_name, default_fn)

        def _node(state: AgentGraphState) -> dict[str, object]:
            finding, errs = run_with_guard(
                agent_name,  # type: ignore[arg-type]
                fn,
                state,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
            )
            return {output_key: finding, "errors": errs}

        return _node

    builder = StateGraph(AgentGraphState)

    builder.add_node(
        "inventory",
        _guarded_node("inventory", analyze_inventory, "inventory_finding"),
    )
    builder.add_node("finance", _guarded_node("finance", analyze_finance, "finance_finding"))
    builder.add_node("demand", _guarded_node("demand", analyze_demand, "demand_finding"))
    builder.add_node(
        "procurement",
        _guarded_node("procurement", analyze_procurement, "procurement_finding"),
    )
    builder.add_node(
        "marketing",
        _guarded_node("marketing", analyze_marketing, "marketing_finding"),
    )
    builder.add_node(
        "central_manager",
        _guarded_node("central_manager", central_manager_synthesize, "central_manager_finding"),
    )
    builder.add_node("optimize_and_validate", optimize_and_validate_node)
    builder.add_node("narrate_plan", make_narrate_plan_node(provider))

    # Stage 1: Inventory, Finance, Demand run concurrently from START
    builder.add_edge(START, "inventory")
    builder.add_edge(START, "finance")
    builder.add_edge(START, "demand")

    # Stage 2: Procurement & Marketing wait for all 3 Stage 1 agents and run concurrently
    builder.add_edge(["inventory", "finance", "demand"], "procurement")
    builder.add_edge(["inventory", "finance", "demand"], "marketing")

    # Stage 3-5: Central Manager -> Deterministic OR-Tools -> Explanation Narration
    builder.add_edge(["procurement", "marketing"], "central_manager")
    builder.add_edge("central_manager", "optimize_and_validate")
    builder.add_edge("optimize_and_validate", "narrate_plan")
    builder.add_edge("narrate_plan", END)

    return builder.compile()


def run_multi_agent_analysis(
    snapshot: BusinessSnapshot,
    *,
    explanation_provider: LLMExplanationProvider | None = None,
    timeout_seconds: int = 15,
    max_retries: int = 2,
    node_overrides: dict[str, AgentCallable] | None = None,
) -> AgentGraphState:
    """Run deterministic analytics followed by the compiled LangGraph workflow."""
    analytics = AnalyticsService.analyze_snapshot(snapshot)
    graph = build_shoppilot_graph(
        explanation_provider=explanation_provider,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        node_overrides=node_overrides,
    )
    initial_state: AgentGraphState = {
        "snapshot": snapshot,
        "analytics": analytics,
        "errors": [],
    }
    return graph.invoke(initial_state)
