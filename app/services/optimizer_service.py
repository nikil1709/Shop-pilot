"""Deterministic Google OR-Tools CP-SAT procurement budget optimizer."""

import uuid
from decimal import Decimal

from ortools.sat.python import cp_model

from app.schemas.agents import (
    ProcurementItemInput,
    ProcurementOptimizationRequest,
    ProcurementOptimizationResult,
    RecommendedPurchaseItem,
    UnresolvedShortage,
)


class OptimizerService:
    """Solves integer, MOQ, pack-size, and reserve-constrained procurement plans."""

    @staticmethod
    def _to_paise(amount: Decimal) -> int:
        return int((amount * 100).quantize(Decimal("1")))

    @staticmethod
    def _from_paise(paise: int) -> Decimal:
        return (Decimal(paise) / Decimal(100)).quantize(Decimal("0.01"))

    @classmethod
    def optimize_procurement(
        cls,
        request: ProcurementOptimizationRequest,
    ) -> ProcurementOptimizationResult:
        """Compute an optimal integer purchase plan strictly within spendable_budget."""
        items_with_shortage = [item for item in request.items if item.shortage > 0]
        if not items_with_shortage:
            return ProcurementOptimizationResult(
                feasible=True,
                status="no_purchases_needed",
                recommended_items=[],
                total_proposed_spend=Decimal("0.00"),
                total_spend=Decimal("0.00"),
                remaining_spendable_budget=request.spendable_budget.quantize(Decimal("0.01")),
                remaining_total_cash=request.total_budget.quantize(Decimal("0.01")),
                unresolved_shortages=[],
                prioritization_reasons=["All tracked items meet or exceed target stock levels."],
                infeasibility_reason=None,
            )

        # Compute unconstrained baseline spend using cheapest offer per product
        cheapest_by_product: dict[uuid.UUID, ProcurementItemInput] = {}
        for item in items_with_shortage:
            current_best = cheapest_by_product.get(item.product_id)
            if current_best is None or item.unit_cost < current_best.unit_cost:
                cheapest_by_product[item.product_id] = item

        total_proposed_spend = sum(
            (offer.unit_cost * offer.shortage for offer in cheapest_by_product.values()),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))

        budget_paise = cls._to_paise(request.spendable_budget)
        if budget_paise <= 0:
            unresolved = [
                UnresolvedShortage(
                    product_id=offer.product_id,
                    product_name=offer.product_name,
                    requested_shortage=offer.shortage,
                    allocated_qty=0,
                    remaining_shortage=offer.shortage,
                    reason="Spendable procurement budget is 0.00 after cash reserve.",
                )
                for offer in cheapest_by_product.values()
            ]
            return ProcurementOptimizationResult(
                feasible=False,
                status="infeasible",
                recommended_items=[],
                total_proposed_spend=total_proposed_spend,
                total_spend=Decimal("0.00"),
                remaining_spendable_budget=Decimal("0.00"),
                remaining_total_cash=request.total_budget.quantize(Decimal("0.01")),
                unresolved_shortages=unresolved,
                prioritization_reasons=[],
                infeasibility_reason=(
                    f"No spendable budget available (total budget {request.total_budget}, "
                    f"minimum cash reserve {request.minimum_cash_reserve})."
                ),
            )

        model = cp_model.CpModel()
        offer_vars: list[
            tuple[ProcurementItemInput, cp_model.IntVar, cp_model.IntVar, cp_model.IntVar, int]
        ] = []
        product_qty_terms: dict[uuid.UUID, list[cp_model.IntVar]] = {}
        product_ordered_flags: dict[uuid.UUID, list[cp_model.IntVar]] = {}
        spend_terms: list[cp_model.LinearExpr] = []
        objective_terms: list[cp_model.LinearExpr] = []

        for idx, item in enumerate(items_with_shortage):
            cost_paise = cls._to_paise(item.unit_cost)
            max_headroom = (
                max(0, item.max_stock_limit - item.current_stock)
                if item.max_stock_limit is not None
                else None
            )
            desired_upper = max(item.shortage, item.min_order_qty)
            if max_headroom is not None:
                desired_upper = min(desired_upper, max_headroom)

            if desired_upper < item.min_order_qty or desired_upper <= 0:
                continue

            max_packs = desired_upper // item.pack_size
            # If pack_size > desired_upper and max_headroom allows 1 pack, allow if <= max_headroom
            if max_packs == 0 and item.pack_size >= item.min_order_qty:
                if max_headroom is None or item.pack_size <= max_headroom:
                    max_packs = 1

            if max_packs <= 0 or cost_paise * item.pack_size > budget_paise:
                continue

            ordered = model.new_bool_var(f"ord_{idx}")
            packs = model.new_int_var(0, max_packs, f"packs_{idx}")
            qty = model.new_int_var(0, max_packs * item.pack_size, f"qty_{idx}")
            covered = model.new_int_var(0, item.shortage, f"cov_{idx}")

            model.add(qty == packs * item.pack_size)
            model.add(qty >= item.min_order_qty).only_enforce_if(ordered)
            model.add(qty == 0).only_enforce_if(ordered.Not())
            model.add(packs >= 1).only_enforce_if(ordered)
            model.add(covered <= qty)

            product_qty_terms.setdefault(item.product_id, []).append(qty)
            product_ordered_flags.setdefault(item.product_id, []).append(ordered)
            spend_terms.append(qty * cost_paise)

            # Weight scaled to integers for CP-SAT: reward covered shortage, small cost tie-breaker
            weight = max(1, int(round(item.priority_score * 1000)))
            overage = model.new_int_var(0, max_packs * item.pack_size, f"over_{idx}")
            model.add(overage >= qty - item.shortage)
            objective_terms.append(covered * weight - overage * 50)

            offer_vars.append((item, ordered, packs, qty, cost_paise))

        if not offer_vars:
            unresolved = [
                UnresolvedShortage(
                    product_id=offer.product_id,
                    product_name=offer.product_name,
                    requested_shortage=offer.shortage,
                    allocated_qty=0,
                    remaining_shortage=offer.shortage,
                    reason=(
                        f"Minimum order ({offer.min_order_qty} units / pack {offer.pack_size}) "
                        f"exceeds spendable budget {request.spendable_budget} or max stock limit."
                    ),
                )
                for offer in cheapest_by_product.values()
            ]
            return ProcurementOptimizationResult(
                feasible=False,
                status="infeasible",
                recommended_items=[],
                total_proposed_spend=total_proposed_spend,
                total_spend=Decimal("0.00"),
                remaining_spendable_budget=request.spendable_budget.quantize(Decimal("0.01")),
                remaining_total_cash=request.total_budget.quantize(Decimal("0.01")),
                unresolved_shortages=unresolved,
                prioritization_reasons=[],
                infeasibility_reason=(
                    f"No single item's minimum order quantity or pack size fits within "
                    f"the spendable budget of {request.spendable_budget}."
                ),
            )

        # At most one supplier per product and total product qty bounded
        for pid, flags in product_ordered_flags.items():
            model.add(sum(flags) <= 1)
            ref_offer = cheapest_by_product[pid]
            if ref_offer.max_stock_limit is not None:
                headroom = max(0, ref_offer.max_stock_limit - ref_offer.current_stock)
                model.add(sum(product_qty_terms[pid]) <= headroom)

        total_spend_expr = sum(spend_terms)
        model.add(total_spend_expr <= budget_paise)

        # Scale priority objective well above paise tie-breaker so utility always dominates cost
        model.maximize(sum(objective_terms) * 1_000_000 - total_spend_expr)

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 5.0
        solver.parameters.num_search_workers = 1
        solve_status = solver.solve(model)

        if solve_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return ProcurementOptimizationResult(
                feasible=False,
                status="infeasible",
                recommended_items=[],
                total_proposed_spend=total_proposed_spend,
                total_spend=Decimal("0.00"),
                remaining_spendable_budget=request.spendable_budget.quantize(Decimal("0.01")),
                remaining_total_cash=request.total_budget.quantize(Decimal("0.01")),
                unresolved_shortages=[],
                prioritization_reasons=[],
                infeasibility_reason="Solver could not find a feasible purchase allocation.",
            )

        recommended_items: list[RecommendedPurchaseItem] = []
        allocated_by_product: dict[uuid.UUID, int] = {}
        total_spend_paise = 0

        for item, _ordered, packs_var, qty_var, cost_paise in offer_vars:
            qty_val = int(solver.value(qty_var))
            packs_val = int(solver.value(packs_var))
            if qty_val <= 0:
                continue
            line_paise = qty_val * cost_paise
            total_spend_paise += line_paise
            allocated_by_product[item.product_id] = (
                allocated_by_product.get(item.product_id, 0) + qty_val
            )
            recommended_items.append(
                RecommendedPurchaseItem(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    supplier_id=item.supplier_id,
                    supplier_name=item.supplier_name,
                    recommended_qty=qty_val,
                    packs_ordered=packs_val,
                    unit_cost=item.unit_cost,
                    line_cost=cls._from_paise(line_paise),
                    post_order_stock=item.current_stock + qty_val,
                    priority_reason=item.priority_reason,
                )
            )

        total_spend = cls._from_paise(total_spend_paise)
        remaining_spendable = (request.spendable_budget - total_spend).quantize(Decimal("0.01"))
        remaining_total_cash = (request.total_budget - total_spend).quantize(Decimal("0.01"))

        unresolved_shortages: list[UnresolvedShortage] = []
        for pid, offer in cheapest_by_product.items():
            alloc = allocated_by_product.get(pid, 0)
            rem = max(0, offer.shortage - alloc)
            if rem > 0:
                unresolved_shortages.append(
                    UnresolvedShortage(
                        product_id=pid,
                        product_name=offer.product_name,
                        requested_shortage=offer.shortage,
                        allocated_qty=alloc,
                        remaining_shortage=rem,
                        reason=(
                            f"Budget limit ({request.spendable_budget}) or pack/MOQ rules "
                            f"capped allocation at {alloc}/{offer.shortage} units."
                        ),
                    )
                )

        if not recommended_items:
            return ProcurementOptimizationResult(
                feasible=False,
                status="infeasible",
                recommended_items=[],
                total_proposed_spend=total_proposed_spend,
                total_spend=Decimal("0.00"),
                remaining_spendable_budget=request.spendable_budget.quantize(Decimal("0.01")),
                remaining_total_cash=request.total_budget.quantize(Decimal("0.01")),
                unresolved_shortages=unresolved_shortages,
                prioritization_reasons=[],
                infeasibility_reason="No feasible integer pack purchase fits the spendable budget.",
            )

        prioritization_reasons = [
            f"{rec.product_name}: ordered {rec.recommended_qty} units ({rec.packs_ordered} packs) "
            f"for {rec.line_cost} — {rec.priority_reason}"
            for rec in recommended_items
        ]
        if unresolved_shortages:
            prioritization_reasons.append(
                f"{len(unresolved_shortages)} product(s) have partial or deferred shortages "
                f"to preserve the minimum cash reserve of {request.minimum_cash_reserve}."
            )

        return ProcurementOptimizationResult(
            feasible=True,
            status="optimal" if solve_status == cp_model.OPTIMAL else "feasible",
            recommended_items=recommended_items,
            total_proposed_spend=total_proposed_spend,
            total_spend=total_spend,
            remaining_spendable_budget=remaining_spendable,
            remaining_total_cash=remaining_total_cash,
            unresolved_shortages=unresolved_shortages,
            prioritization_reasons=prioritization_reasons,
            infeasibility_reason=None,
        )
