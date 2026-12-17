"""Analytical agent implementations and deterministic optimizer/narration graph nodes."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from decimal import Decimal

from app.agents.llm_provider import (
    DeterministicExplanationProvider,
    LLMExplanationProvider,
)
from app.agents.state import AgentGraphState
from app.schemas.agents import (
    ActionPlanDraft,
    ActionPlanItemDraft,
    AgentFindingContract,
    AgentName,
    AgentSignal,
    EvidenceItem,
    ExplainableRecommendationContract,
    ProcurementOptimizationRequest,
)
from app.services.optimizer_service import OptimizerService


def run_with_guard(
    agent_name: AgentName,
    fn: Callable[[AgentGraphState], AgentFindingContract],
    state: AgentGraphState,
    *,
    timeout_seconds: int = 15,
    max_retries: int = 2,
) -> tuple[AgentFindingContract, list[str]]:
    """Execute an agent node with bounded retries, timeout, and graceful fallback."""
    last_error = "unknown error"
    for attempt in range(max_retries + 1):
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(fn, state)
                finding = future.result(timeout=timeout_seconds)
                return finding, []
        except FuturesTimeout:
            last_error = f"{agent_name} timed out after {timeout_seconds}s (attempt {attempt + 1})"
        except Exception as exc:
            last_error = f"{agent_name} failed (attempt {attempt + 1}): {exc}"

    fallback = AgentFindingContract(
        agent_name=agent_name,
        status="failed",
        summary=f"{agent_name} agent could not complete; deterministic fallback applied.",
        confidence=Decimal("0.000"),
        uncertainty_notes=[last_error],
        missing_data=[f"{agent_name}_agent_unavailable"],
    )
    return fallback, [last_error]


def analyze_inventory(state: AgentGraphState) -> AgentFindingContract:
    """Inventory Agent: inspects shortages, expiry risks, and overstocked items."""
    snapshot = state["snapshot"]
    signals: list[AgentSignal] = []
    evidence: list[EvidenceItem] = []

    low_items = [p for p in snapshot.products if p.needs_reorder]
    expiring_items = [p for p in snapshot.products if p.expiring_soon_stock > 0]
    expired_items = [p for p in snapshot.products if p.expired_stock > 0]
    overstocked_items = [p for p in snapshot.products if p.is_overstocked]

    for prod in low_items:
        signals.append(
            AgentSignal(
                signal_type="low_stock",
                product_id=prod.product_id,
                severity="critical" if prod.sellable_stock <= 5 else "warning",
                metric_name="sellable_stock",
                metric_value=f"{prod.sellable_stock}/{prod.target_stock}",
                detail=(
                    f"{prod.name} has {prod.sellable_stock} sellable units "
                    f"(target {prod.target_stock})."
                ),
            )
        )
        evidence.append(
            EvidenceItem(
                entity_type="product",
                entity_id=str(prod.product_id),
                fact=f"{prod.name} sellable={prod.sellable_stock}, target={prod.target_stock}",
            )
        )

    for prod in expiring_items:
        signals.append(
            AgentSignal(
                signal_type="expiring_soon",
                product_id=prod.product_id,
                severity="warning",
                metric_name="expiring_soon_stock",
                metric_value=str(prod.expiring_soon_stock),
                detail=(
                    f"{prod.name} has {prod.expiring_soon_stock} units expiring within "
                    f"{snapshot.expiring_within_days} days."
                ),
            )
        )

    for prod in overstocked_items:
        signals.append(
            AgentSignal(
                signal_type="overstock",
                product_id=prod.product_id,
                severity="info",
                metric_name="excess_over_target",
                metric_value=str(prod.excess_over_target),
                detail=(
                    f"{prod.name} is overstocked ({prod.sellable_stock} vs "
                    f"target {prod.target_stock})."
                ),
            )
        )

    summary = (
        f"Evaluated {len(snapshot.products)} active products: {len(low_items)} low-stock, "
        f"{len(expiring_items)} expiring soon, {len(expired_items)} with expired stock, "
        f"and {len(overstocked_items)} overstocked."
    )
    return AgentFindingContract(
        agent_name="inventory",
        status="ok",
        summary=summary,
        signals=signals,
        structured_payload={
            "low_stock_product_ids": [str(p.product_id) for p in low_items],
            "expiring_product_ids": [str(p.product_id) for p in expiring_items],
            "overstocked_product_ids": [str(p.product_id) for p in overstocked_items],
        },
        evidence=evidence,
        confidence=Decimal("0.950") if snapshot.products else Decimal("0.500"),
        uncertainty_notes=[],
        missing_data=[],
    )


def analyze_finance(state: AgentGraphState) -> AgentFindingContract:
    """Finance Agent: enforces budget/reserve limits and distinguishes profit vs. spendable cash."""
    snapshot = state["snapshot"]
    fin = snapshot.finance
    signals: list[AgentSignal] = [
        AgentSignal(
            signal_type="spendable_budget",
            severity="warning" if fin.spendable_procurement_budget <= Decimal("0.00") else "info",
            metric_name="spendable_procurement_budget",
            metric_value=str(fin.spendable_procurement_budget),
            detail=(
                f"Spendable budget is {snapshot.currency} {fin.spendable_procurement_budget} "
                f"(total {fin.total_budget} minus reserve {fin.minimum_cash_reserve} "
                f"and allocated {fin.allocated_budget})."
            ),
        ),
        AgentSignal(
            signal_type="net_profit",
            severity="warning" if fin.estimated_net_profit < Decimal("0.00") else "info",
            metric_name="estimated_net_profit",
            metric_value=str(fin.estimated_net_profit),
            detail=(
                f"Period revenue {fin.revenue}, COGS {fin.cogs}, gross profit {fin.gross_profit}, "
                f"expenses {fin.operating_expenses}."
            ),
        ),
    ]
    missing = ["no_active_budget"] if not fin.budget_configured else []
    uncertainty = (
        ["Active purchasing budget is not configured; procurement spend defaults to 0.00."]
        if not fin.budget_configured
        else []
    )
    return AgentFindingContract(
        agent_name="finance",
        status="ok",
        summary=(
            f"Spendable procurement cash: {snapshot.currency} {fin.spendable_procurement_budget}; "
            f"minimum cash reserve: {snapshot.currency} {fin.minimum_cash_reserve}; "
            f"estimated net profit: {snapshot.currency} {fin.estimated_net_profit}."
        ),
        signals=signals,
        structured_payload={
            "budget_configured": fin.budget_configured,
            "total_budget": str(fin.total_budget),
            "minimum_cash_reserve": str(fin.minimum_cash_reserve),
            "spendable_procurement_budget": str(fin.spendable_procurement_budget),
            "estimated_net_profit": str(fin.estimated_net_profit),
        },
        evidence=[
            EvidenceItem(
                entity_type="finance_summary",
                entity_id=str(snapshot.shop_id),
                fact=(
                    f"revenue={fin.revenue}, gross_profit={fin.gross_profit}, "
                    f"spendable_budget={fin.spendable_procurement_budget}"
                ),
            )
        ],
        confidence=Decimal("0.980") if fin.budget_configured else Decimal("0.700"),
        uncertainty_notes=uncertainty,
        missing_data=missing,
    )


def analyze_demand(state: AgentGraphState) -> AgentFindingContract:
    """Demand Agent: evaluates sales velocity, stock cover, and explicit no-history fallbacks."""
    analytics = state["analytics"]
    signals: list[AgentSignal] = []
    evidence: list[EvidenceItem] = []
    uncertainty_notes: list[str] = []
    missing_data: list[str] = []

    fallback_count = 0
    for pa in analytics.products:
        if pa.is_demand_fallback:
            fallback_count += 1
            missing_data.append(f"no_sales_history_for_{pa.sku}")
            uncertainty_notes.extend(pa.uncertainty_notes)
        else:
            evidence.append(
                EvidenceItem(
                    entity_type="sales_history",
                    entity_id=str(pa.product_id),
                    fact=(
                        f"{pa.name} daily_avg={pa.daily_demand_estimate}, "
                        f"days_of_cover={pa.days_of_cover}"
                    ),
                )
            )

        if pa.days_of_cover is not None and pa.days_of_cover <= 5.0 and pa.shortage_to_target > 0:
            signals.append(
                AgentSignal(
                    signal_type="stockout_risk",
                    product_id=pa.product_id,
                    severity="critical" if pa.days_of_cover <= 2.5 else "warning",
                    metric_name="days_of_cover",
                    metric_value=str(pa.days_of_cover),
                    detail=(
                        f"{pa.name} has {pa.days_of_cover} days of cover at "
                        f"{pa.daily_demand_estimate}/day ({pa.forecast_method})."
                    ),
                )
            )

    confidence = Decimal("0.900") if fallback_count == 0 else Decimal("0.720")
    return AgentFindingContract(
        agent_name="demand",
        status="ok",
        summary=(
            f"Analyzed demand for {len(analytics.products)} products "
            f"({len(analytics.products) - fallback_count} with verified history, "
            f"{fallback_count} using target-stock cycle fallback)."
        ),
        signals=signals,
        structured_payload={
            "fallback_product_count": fallback_count,
            "prioritized_product_ids": [
                str(p.product_id)
                for p in sorted(analytics.products, key=lambda x: x.priority_score, reverse=True)
                if p.shortage_to_target > 0
            ],
        },
        evidence=evidence,
        confidence=confidence,
        uncertainty_notes=uncertainty_notes,
        missing_data=missing_data,
    )


def analyze_procurement(state: AgentGraphState) -> AgentFindingContract:
    """Procurement Agent: prepares constrained purchase candidates from Stage 1 findings."""
    snapshot = state["snapshot"]
    analytics = state["analytics"]
    inv_finding = state.get("inventory_finding")
    fin_finding = state.get("finance_finding")

    signals: list[AgentSignal] = []
    evidence: list[EvidenceItem] = []

    if analytics.total_proposed_spend_unconstrained > snapshot.finance.spendable_procurement_budget:
        signals.append(
            AgentSignal(
                signal_type="budget_pressure",
                severity="warning",
                metric_name="unconstrained_vs_spendable",
                metric_value=(
                    f"{analytics.total_proposed_spend_unconstrained} vs "
                    f"{snapshot.finance.spendable_procurement_budget}"
                ),
                detail=(
                    f"Full restock costs {snapshot.currency} "
                    f"{analytics.total_proposed_spend_unconstrained}, exceeding spendable budget "
                    f"{snapshot.currency} {snapshot.finance.spendable_procurement_budget}."
                ),
            )
        )

    for item in analytics.candidate_procurement_items:
        evidence.append(
            EvidenceItem(
                entity_type="supplier_offer",
                entity_id=str(item.product_id),
                fact=(
                    f"{item.product_name} via {item.supplier_name}: "
                    f"unit_cost={item.unit_cost}, moq={item.min_order_qty}, pack={item.pack_size}"
                ),
            )
        )

    upstream_missing: list[str] = []
    for f in (inv_finding, fin_finding):
        if f and f.status == "failed":
            upstream_missing.append(f"upstream_{f.agent_name}_failed")

    return AgentFindingContract(
        agent_name="procurement",
        status="partial" if upstream_missing else "ok",
        summary=(
            f"Prepared {len(analytics.candidate_procurement_items)} supplier purchase offers "
            f"covering {analytics.total_shortage_units} shortage units "
            f"(unconstrained cost {snapshot.currency} "
            f"{analytics.total_proposed_spend_unconstrained})."
        ),
        signals=signals,
        structured_payload={
            "candidate_count": len(analytics.candidate_procurement_items),
            "unconstrained_spend": str(analytics.total_proposed_spend_unconstrained),
        },
        evidence=evidence,
        confidence=Decimal("0.920") if not upstream_missing else Decimal("0.700"),
        uncertainty_notes=[],
        missing_data=upstream_missing,
    )


def analyze_marketing(state: AgentGraphState) -> AgentFindingContract:
    """Marketing Agent: proposes promotions only for overstocked or near-expiry items."""
    snapshot = state["snapshot"]
    promo_proposals: list[dict[str, object]] = []
    signals: list[AgentSignal] = []
    evidence: list[EvidenceItem] = []

    for prod in snapshot.products:
        if prod.expiring_soon_stock > 0:
            discount_pct = 15
            promo_proposals.append(
                {
                    "product_id": str(prod.product_id),
                    "product_name": prod.name,
                    "reason": "near_expiry",
                    "recommended_discount_pct": discount_pct,
                    "units_at_risk": prod.expiring_soon_stock,
                }
            )
            signals.append(
                AgentSignal(
                    signal_type="expiry_clearance_promo",
                    product_id=prod.product_id,
                    severity="warning",
                    metric_name="recommended_discount_pct",
                    metric_value=f"{discount_pct}%",
                    detail=(
                        f"Offer {discount_pct}% clearance discount on {prod.expiring_soon_stock} "
                        f"near-expiry units of {prod.name}."
                    ),
                )
            )
            evidence.append(
                EvidenceItem(
                    entity_type="product",
                    entity_id=str(prod.product_id),
                    fact=f"{prod.name} expiring_soon_stock={prod.expiring_soon_stock}",
                )
            )
        elif prod.is_overstocked:
            discount_pct = 10
            promo_proposals.append(
                {
                    "product_id": str(prod.product_id),
                    "product_name": prod.name,
                    "reason": "overstock",
                    "recommended_discount_pct": discount_pct,
                    "excess_units": prod.excess_over_target,
                }
            )
            signals.append(
                AgentSignal(
                    signal_type="overstock_promo",
                    product_id=prod.product_id,
                    severity="info",
                    metric_name="recommended_discount_pct",
                    metric_value=f"{discount_pct}%",
                    detail=(
                        f"Run {discount_pct}% bundle/discount on overstocked {prod.name} "
                        f"({prod.sellable_stock} vs target {prod.target_stock}) to free cash."
                    ),
                )
            )
            evidence.append(
                EvidenceItem(
                    entity_type="product",
                    entity_id=str(prod.product_id),
                    fact=(
                        f"{prod.name} sellable={prod.sellable_stock}, target={prod.target_stock}"
                    ),
                )
            )

    return AgentFindingContract(
        agent_name="marketing",
        status="ok",
        summary=(
            f"Identified {len(promo_proposals)} targeted promotion candidates "
            "(near-expiry or overstocked items only)."
        ),
        signals=signals,
        structured_payload={"promotions": promo_proposals},
        evidence=evidence,
        confidence=Decimal("0.880") if promo_proposals else Decimal("0.800"),
        uncertainty_notes=[
            "Promotional elasticity is estimated conservatively; owner approval required."
        ]
        if promo_proposals
        else [],
        missing_data=[],
    )


def central_manager_synthesize(state: AgentGraphState) -> AgentFindingContract:
    """Central AI Manager: reconciles specialist proposals and enforces conflict rules."""
    snapshot = state["snapshot"]
    analytics = state["analytics"]
    marketing_finding = state.get("marketing_finding")
    fin = snapshot.finance

    conflicts: list[str] = []
    if analytics.total_proposed_spend_unconstrained > fin.spendable_procurement_budget:
        proposed = analytics.total_proposed_spend_unconstrained
        conflicts.append(
            f"Procurement demand ({snapshot.currency} {proposed}) "
            f"exceeds spendable budget ({snapshot.currency} {fin.spendable_procurement_budget}); "
            "deferring to deterministic OR-Tools optimizer."
        )

    overstocked_names = [p.name for p in snapshot.products if p.is_overstocked]
    if overstocked_names:
        conflicts.append(
            f"Blocked additional purchases for overstocked items ({', '.join(overstocked_names)}); "
            "routed to Marketing clearance."
        )

    promo_count = (
        len(marketing_finding.structured_payload.get("promotions", []))
        if marketing_finding and marketing_finding.status != "failed"
        else 0
    )

    return AgentFindingContract(
        agent_name="central_manager",
        status="ok",
        summary=(
            f"Synthesized specialist findings: {len(analytics.candidate_procurement_items)} "
            f"restock offers submitted to OR-Tools optimization and {promo_count} promotional "
            "actions queued for owner approval."
        ),
        signals=[
            AgentSignal(
                signal_type="conflict_resolution",
                severity="warning" if conflicts else "info",
                metric_name="conflicts_resolved",
                metric_value=str(len(conflicts)),
                detail="; ".join(conflicts) if conflicts else "No inter-agent conflicts.",
            )
        ],
        structured_payload={"conflicts": conflicts, "promo_count": promo_count},
        evidence=[],
        confidence=Decimal("0.940"),
        uncertainty_notes=[],
        missing_data=[],
    )


def optimize_and_validate_node(state: AgentGraphState) -> dict[str, object]:
    """Run deterministic OR-Tools optimizer and construct explainable recommendations & plan."""
    snapshot = state["snapshot"]
    analytics = state["analytics"]
    fin = snapshot.finance

    opt_req = ProcurementOptimizationRequest(
        total_budget=fin.total_budget,
        minimum_cash_reserve=fin.minimum_cash_reserve,
        spendable_budget=fin.spendable_procurement_budget,
        items=analytics.candidate_procurement_items,
    )
    opt_result = OptimizerService.optimize_procurement(opt_req)

    recommendations: list[ExplainableRecommendationContract] = []
    plan_items: list[ActionPlanItemDraft] = []

    for rec in opt_result.recommended_items:
        recommendations.append(
            ExplainableRecommendationContract(
                product_id=rec.product_id,
                agent_name="procurement",
                action_type="purchase_order",
                title=f"Restock {rec.product_name} (+{rec.recommended_qty} units)",
                rationale=(
                    f"Order {rec.recommended_qty} units ({rec.packs_ordered} packs) from "
                    f"{rec.supplier_name} at {snapshot.currency} {rec.unit_cost}/unit "
                    f"(line total {snapshot.currency} {rec.line_cost}). {rec.priority_reason}."
                ),
                supporting_facts=[
                    EvidenceItem(
                        entity_type="optimizer_allocation",
                        entity_id=str(rec.product_id),
                        fact=(
                            f"qty={rec.recommended_qty}, cost={rec.line_cost}, "
                            f"post_order_stock={rec.post_order_stock}"
                        ),
                    )
                ],
                estimated_effect={
                    "spend": str(rec.line_cost),
                    "post_order_stock": rec.post_order_stock,
                },
                confidence=Decimal("0.950"),
                uncertainty_notes=[],
                missing_data=[],
                approval_required=True,
            )
        )
        plan_items.append(
            ActionPlanItemDraft(
                product_id=rec.product_id,
                supplier_id=rec.supplier_id,
                action_type="purchase_order",
                recommended_qty=rec.recommended_qty,
                unit_price=rec.unit_cost,
                line_cost=rec.line_cost,
                priority_reason=rec.priority_reason,
            )
        )

    marketing_finding = state.get("marketing_finding")
    if marketing_finding and marketing_finding.status != "failed":
        for promo in marketing_finding.structured_payload.get("promotions", []):
            pid = promo.get("product_id")
            pname = promo.get("product_name", "Product")
            pct = promo.get("recommended_discount_pct", 10)
            reason = promo.get("reason", "promotion")
            recommendations.append(
                ExplainableRecommendationContract(
                    product_id=pid,
                    agent_name="marketing",
                    action_type="promotional_discount",
                    title=f"Apply {pct}% promotional discount on {pname}",
                    rationale=(
                        f"Recommended due to {reason} to accelerate stock turnover "
                        "and prevent waste."
                    ),
                    supporting_facts=[
                        EvidenceItem(
                            entity_type="marketing_signal",
                            entity_id=str(pid),
                            fact=f"reason={reason}, discount_pct={pct}",
                        )
                    ],
                    estimated_effect={"discount_pct": pct},
                    confidence=Decimal("0.850"),
                    uncertainty_notes=["Demand lift from discount is an estimate."],
                    missing_data=[],
                    approval_required=True,
                )
            )

    if not opt_result.feasible and opt_result.infeasibility_reason:
        recommendations.append(
            ExplainableRecommendationContract(
                product_id=None,
                agent_name="finance",
                action_type="budget_alert",
                title="Purchasing budget insufficient for minimum order requirements",
                rationale=opt_result.infeasibility_reason,
                supporting_facts=[
                    EvidenceItem(
                        entity_type="finance_summary",
                        entity_id=str(snapshot.shop_id),
                        fact=(
                            f"spendable={fin.spendable_procurement_budget}, "
                            f"reserve={fin.minimum_cash_reserve}"
                        ),
                    )
                ],
                estimated_effect={"total_spend": "0.00"},
                confidence=Decimal("0.980"),
                uncertainty_notes=[],
                missing_data=[],
                approval_required=False,
            )
        )

    draft = ActionPlanDraft(
        total_proposed_spend=opt_result.total_proposed_spend,
        feasible_spend=opt_result.total_spend,
        remaining_cash=opt_result.remaining_total_cash,
        narrative_summary="",
        optimizer_metadata=opt_result.model_dump(mode="json"),
        items=plan_items,
    )

    return {
        "optimization_result": opt_result,
        "recommendations": recommendations,
        "action_plan_draft": draft,
    }


def make_narrate_plan_node(
    explanation_provider: LLMExplanationProvider,
) -> Callable[[AgentGraphState], dict[str, object]]:
    """Build the final narration node with graceful deterministic fallback."""

    def _narrate(state: AgentGraphState) -> dict[str, object]:
        snapshot = state["snapshot"]
        opt_result = state["optimization_result"]
        findings = [
            f
            for f in (
                state.get("inventory_finding"),
                state.get("finance_finding"),
                state.get("demand_finding"),
                state.get("procurement_finding"),
                state.get("marketing_finding"),
                state.get("central_manager_finding"),
            )
            if f is not None
        ]
        errors: list[str] = []
        try:
            narrative = explanation_provider.narrate_action_plan(
                snapshot=snapshot,
                findings=findings,
                optimization=opt_result,
            )
        except Exception as exc:
            errors.append(f"explanation_provider failed, using deterministic fallback: {exc}")
            narrative = DeterministicExplanationProvider().narrate_action_plan(
                snapshot=snapshot,
                findings=findings,
                optimization=opt_result,
            )

        updated_draft = state["action_plan_draft"].model_copy(
            update={"narrative_summary": narrative}
        )
        return {
            "narrative_summary": narrative,
            "action_plan_draft": updated_draft,
            "errors": errors,
        }

    return _narrate
