"""Provider protocol and deterministic fallback for action-plan narration."""

from typing import Protocol

from app.schemas.agents import (
    AgentFindingContract,
    BusinessSnapshot,
    ProcurementOptimizationResult,
)


class LLMExplanationProvider(Protocol):
    """Interface for LLM-backed narrative generation (swappable without touching business math)."""

    def narrate_action_plan(
        self,
        *,
        snapshot: BusinessSnapshot,
        findings: list[AgentFindingContract],
        optimization: ProcurementOptimizationResult,
    ) -> str:
        """Produce a concise owner-facing summary grounded strictly in verified results."""


class DeterministicExplanationProvider:
    """Offline fallback explainer built solely from verified optimizer and finding metrics."""

    def narrate_action_plan(
        self,
        *,
        snapshot: BusinessSnapshot,
        findings: list[AgentFindingContract],
        optimization: ProcurementOptimizationResult,
    ) -> str:
        """Generate a factual business summary without external LLM calls."""
        lines: list[str] = [
            f"ShopPilot Analysis for {snapshot.shop_name} (as of {snapshot.as_of_date}):"
        ]
        if optimization.feasible and optimization.recommended_items:
            lines.append(
                f"Recommended feasible procurement spend: {snapshot.currency} "
                f"{optimization.total_spend} (proposed unconstrained: {snapshot.currency} "
                f"{optimization.total_proposed_spend}), keeping {snapshot.currency} "
                f"{optimization.remaining_total_cash} total cash including minimum reserve "
                f"{snapshot.currency} {snapshot.finance.minimum_cash_reserve}."
            )
            top_items = ", ".join(
                f"{item.product_name} x{item.recommended_qty} "
                f"({snapshot.currency} {item.line_cost})"
                for item in optimization.recommended_items
            )
            lines.append(f"Priority purchases: {top_items}.")
        elif optimization.status == "no_purchases_needed":
            lines.append("All active products meet or exceed target stock levels.")
        else:
            lines.append(
                f"No feasible purchase plan could be constructed: "
                f"{optimization.infeasibility_reason or 'budget constraints'}."
            )

        if optimization.unresolved_shortages:
            deferred = ", ".join(
                f"{u.product_name} (short {u.remaining_shortage})"
                for u in optimization.unresolved_shortages
            )
            lines.append(f"Deferred shortages due to budget/pack rules: {deferred}.")

        failed_agents = [f.agent_name for f in findings if f.status == "failed"]
        if failed_agents:
            lines.append(
                f"Note: Partial analysis completed; fallback used for: {', '.join(failed_agents)}."
            )

        return " ".join(lines)
