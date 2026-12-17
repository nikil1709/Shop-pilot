from collections import defaultdict
from datetime import date
from math import ceil, floor

from .calculations import margin_met, offer_terms
from .forecasting import forecast
from .knowledge import enrich
from .schemas import (
    AdditionalSales,
    Candidate,
    Comparison,
    DecisionPacket,
    DecisionRequest,
    ForecastRequest,
)


def _select(options: list[Comparison], budget: int, headroom: dict[str, int]) -> list[Comparison]:
    # Whole proposals are indivisible. The upper bound prunes branches that cannot improve value.
    options.sort(key=lambda item: (-item.conservative_contribution_paise, item.campaign_id))
    suffix = [0] * (len(options) + 1)
    for index in range(len(options) - 1, -1, -1):
        suffix[index] = suffix[index + 1] + options[index].conservative_contribution_paise
    best_score = 0
    best: list[Comparison] = []
    chosen: list[Comparison] = []
    used: dict[str, int] = defaultdict(int)

    def visit(index: int, remaining: int, score: int) -> None:
        nonlocal best, best_score
        if score > best_score:
            best_score, best = score, chosen.copy()
        if score + suffix[index] <= best_score or index == len(options):
            return
        item = options[index]
        product = item.product_id
        claim = item.stock_claim_units
        if item.spend_paise <= remaining and used[product] + claim <= headroom[product]:
            used[product] += claim
            chosen.append(item)
            visit(
                index + 1,
                remaining - item.spend_paise,
                score + item.conservative_contribution_paise,
            )
            chosen.pop()
            used[product] -= claim
        visit(index + 1, remaining, score)

    visit(0, budget, 0)
    return best


def _compare(candidate: Candidate, request: DecisionRequest, products, demand, headroom):
    finance = request.finance_management_agent
    customer = request.customer_behaviour_agent
    product = products.get(candidate.product_id)
    baseline = demand.get(candidate.product_id)
    result = Comparison(
        campaign_id=candidate.campaign_id,
        channel=candidate.channel,
        product_id=candidate.product_id,
        spend_paise=candidate.spend_paise,
        expected_new_customers=candidate.expected_new_customers,
    )
    missing = []
    if product is None or baseline is None:
        missing.append(f"Inventory and baseline demand for {candidate.product_id}")
        result.risks.extend(missing)
        return result, missing
    if product.unit and baseline.unit and product.unit != baseline.unit:
        missing.append(f"Matching stock and demand units for {candidate.product_id}")
        result.risks.extend(missing)
        return result, missing
    low, expected, high = (
        candidate.conservative_incremental_orders,
        candidate.expected_incremental_orders,
        candidate.optimistic_incremental_orders,
    )
    if expected is not None:
        result.demand_provenance = "simulation"
    elif candidate.historical_period_days != customer.forecast_horizon_days:
        missing.append(f"Comparable period length for {candidate.campaign_id} historical orders")
    elif len(candidate.historical_incremental_orders) < 6:
        missing.append(
            f"At least six historical incremental order counts for {candidate.campaign_id}"
        )
    else:
        prediction = forecast(
            ForecastRequest(
                series=candidate.historical_incremental_orders,
                metric="orders",
            )
        )
        low = floor(prediction.conservative[0])
        expected = round(prediction.expected[0])
        high = ceil(prediction.optimistic[0])
        result.demand_provenance = "statistical_forecast"
        result.forecast_method = prediction.method
        if (
            candidate.expected_new_customers is not None
            and candidate.expected_new_customers > expected
        ):
            missing.append(
                f"New-customer estimate within expected orders for {candidate.campaign_id}"
            )
    if missing:
        result.risks.extend(missing)
        return result, missing
    regular, price, units, contribution = offer_terms(product, candidate.offer)
    start = max(request.as_of_date, date.today())
    expires_during = (
        product.expiry_date is not None
        and (product.expiry_date - start).days < customer.forecast_horizon_days
    )
    risks = result.risks
    if not product.safe_to_sell or expires_during:
        risks.append("Product is unsafe or expires during or before the campaign.")
    if candidate.channel in {"WhatsApp Business", "Loyalty"} and not candidate.consent_confirmed:
        risks.append("Confirm customer consent for direct outreach.")
    if not margin_met(price, contribution, finance.minimum_contribution_margin_percent):
        risks.append("Offer falls below the finance contribution margin.")
    covered_baseline = candidate.baseline_orders_receiving_offer
    if covered_baseline * candidate.offer.paid_units > baseline.quantity:
        risks.append("Offer exposure exceeds the supplied baseline demand.")
    if covered_baseline and (
        price != regular or candidate.offer.free_units or candidate.offer.reward_cost_paise
    ):
        risks.append("Estimated contribution accounts for offers redeemed by baseline buyers.")
    elif price != regular or candidate.offer.free_units or candidate.offer.reward_cost_paise:
        missing.append(
            f"Expected full-price purchases receiving the offer for {candidate.campaign_id}"
        )
        # Zero is a valid explicit estimate, but omission provides no cannibalisation evidence.
        if "baseline_orders_receiving_offer" in candidate.model_fields_set:
            missing.clear()
    baseline_loss = covered_baseline * (
        regular - product.variable_cost_paise * candidate.offer.paid_units - contribution
    )
    claim = high * units + (covered_baseline * candidate.offer.free_units)
    additional = expected * units + (covered_baseline * candidate.offer.free_units)
    blockers = [risk for risk in risks if not risk.startswith("Estimated contribution")]
    if claim > headroom[candidate.product_id]:
        blockers.append("Optimistic demand exceeds sellable stock after reserves and baseline.")
    if candidate.spend_paise > finance.marketing_budget_paise:
        blockers.append("Campaign exceeds the available marketing budget.")
    conservative = low * contribution - baseline_loss
    conservative -= candidate.spend_paise
    if conservative <= 0:
        blockers.append("Conservative incremental contribution does not cover campaign costs.")
    result.risks = list(dict.fromkeys([*risks, *blockers, *missing]))
    if missing:
        return result, missing
    result.incremental_revenue_paise = expected * price - covered_baseline * (regular - price)
    result.conservative_contribution_paise = conservative
    result.expected_contribution_paise = (
        expected * contribution - baseline_loss - candidate.spend_paise
    )
    result.optimistic_contribution_paise = (
        high * contribution - baseline_loss - candidate.spend_paise
    )
    result.additional_units = additional
    result.stock_claim_units = claim
    result.eligible = not blockers
    if product.stock_condition != "normal" and result.eligible:
        result.risks.append(f"Clearance candidate: {product.stock_condition.replace('_', ' ')}.")
    if product.holding_cost_per_unit_paise is not None and result.eligible:
        result.risks.append(
            f"Holding cost INR {product.holding_cost_per_unit_paise / 100:.2f} per unit."
        )
    return result, missing


def decide(request: DecisionRequest, *, compare_only: bool = False) -> DecisionPacket:
    finance = request.finance_management_agent
    inventory = request.inventory_management_agent
    customer = request.customer_behaviour_agent
    missing = [
        label
        for value, label in [
            (finance, "Finance marketing budget and minimum contribution margin"),
            (inventory, "Current inventory and reserved stock"),
            (customer, "Customer demand forecast and horizon"),
            (request.candidates, "Historical campaign performance or campaign scenario estimates"),
        ]
        if not value
    ]
    if missing:
        return enrich(
            DecisionPacket(
                request_id=request.request_id,
                status="requires_additional_information",
                missing_information=missing,
                explanation="Supply the missing inputs before planning.",
            ),
            request,
        )
    products = {item.product_id: item for item in inventory.products}
    demand = {item.product_id: item for item in customer.estimated_baseline_demand}
    headroom = {
        key: max(
            0,
            item.available_stock
            - item.reserved_stock
            - item.safety_stock
            - (demand[key].upper_quantity or demand[key].quantity),
        )
        for key, item in products.items()
        if key in demand
    }
    compared = []
    for candidate in request.candidates:
        comparison, gaps = _compare(candidate, request, products, demand, headroom)
        compared.append(comparison)
        missing.extend(gaps)
    eligible = [item for item in compared if item.eligible]
    if compare_only:
        eligible = (
            [max(eligible, key=lambda item: item.conservative_contribution_paise)]
            if eligible
            else []
        )
    selected = _select(eligible, finance.marketing_budget_paise, headroom)
    status = (
        "recommended"
        if selected
        else "requires_additional_information"
        if missing
        else "no_feasible_campaign"
    )
    risks = []
    if customer.forecast_confidence == "low":
        risks.append("Baseline demand confidence is low. Verify stock before approval.")
    if any(item.upper_quantity is None for item in demand.values()):
        risks.append("Some baseline demand estimates lack an upper bound.")
    if request.season:
        risks.append(
            "Seasonal context was supplied. Confirm that the input scenarios reflect its evidence."
            if customer.seasonal_evidence
            else "No seasonal uplift was assumed."
        )
    if customer.preferred_channels and any(
        item.channel not in customer.preferred_channels for item in selected
    ):
        risks.append(
            "Validate proposed channels against the supplied customer channel preferences."
        )
    evidence = {item.demand_provenance for item in (selected or compared)} - {None}
    provenance = "mixed" if len(evidence) > 1 else next(iter(evidence), "simulation")
    packet = DecisionPacket(
        request_id=request.request_id,
        status=status,
        provenance=provenance,
        comparisons=compared,
        confidence=customer.forecast_confidence
        if status != "requires_additional_information"
        else "insufficient_data",
        assumptions=[
            "Campaigns share one horizon. Comparisons identify order estimate sources.",
            "Selected campaigns assume disjoint audiences. Validate overlap before approval.",
            "Only current stock is counted. Replenishment and holding-cost savings are excluded.",
        ],
        risks=risks,
        missing_information=sorted(set(missing)),
        explanation="Review the campaign comparisons and constraint findings.",
    )
    if selected:
        spend = sum(item.spend_paise for item in selected)
        sales: dict[str, int] = defaultdict(int)
        for item in selected:
            sales[item.product_id] += item.additional_units
        packet = DecisionPacket.model_validate(
            {
                **packet.model_dump(),
                "recommended_action": "Review the proposed campaign allocation for human approval.",
                "recommended_campaigns": selected,
                "estimated_marketing_cost_inr": spend / 100,
                "estimated_incremental_revenue_inr": sum(
                    item.incremental_revenue_paise for item in selected
                )
                / 100,
                "estimated_net_contribution_inr": sum(
                    item.expected_contribution_paise for item in selected
                )
                / 100,
                "estimated_additional_sales": [
                    AdditionalSales(product_id=key, quantity=value, unit=products[key].unit)
                    for key, value in sales.items()
                ],
                "budget_utilisation_percent": (
                    spend * 100 / finance.marketing_budget_paise
                    if finance.marketing_budget_paise
                    else None
                ),
                "budget_compliance": True,
                "inventory_compliance": True,
                "margin_compliance": True,
                "explanation": "Selected by conservative contribution and supplied limits.",
            }
        )
    return enrich(packet, request)
