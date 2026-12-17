"""Non-mutating Business Decision Lab simulation service."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai import SimulationRun
from app.schemas.agents import (
    ProcurementItemInput,
    ProcurementOptimizationRequest,
)
from app.schemas.simulations import (
    SimulationCreateRequest,
    SimulationProductProjection,
    SimulationResponse,
    SpendingComparison,
)
from app.services.analytics_service import AnalyticsService
from app.services.finance_service import FinanceService
from app.services.optimizer_service import OptimizerService
from app.services.snapshot_service import SnapshotService


class SimulationService:
    """Runs what-if procurement & demand scenarios without modifying live shop records."""

    @classmethod
    def run_simulation(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: SimulationCreateRequest,
    ) -> SimulationResponse:
        """Simulate budget, reserve, priority, supplier price, demand, and discount changes."""
        snapshot = SnapshotService.build_snapshot(db, shop_id=shop_id)
        analytics = AnalyticsService.analyze_snapshot(snapshot)
        fin = snapshot.finance

        baseline_plan = OptimizerService.optimize_procurement(
            ProcurementOptimizationRequest(
                total_budget=fin.total_budget,
                minimum_cash_reserve=fin.minimum_cash_reserve,
                spendable_budget=fin.spendable_procurement_budget,
                items=analytics.candidate_procurement_items,
            )
        )

        # Resolve simulated budget & reserve in-memory
        sim_total_budget = (
            payload.total_budget.quantize(Decimal("0.01"))
            if payload.total_budget is not None
            else fin.total_budget
        )
        sim_reserve = (
            payload.minimum_cash_reserve.quantize(Decimal("0.01"))
            if payload.minimum_cash_reserve is not None
            else fin.minimum_cash_reserve
        )
        sim_spendable = FinanceService.compute_spendable_budget(
            sim_total_budget,
            sim_reserve,
            fin.allocated_budget,
        )

        assumptions: list[str] = [
            "Simulation is strictly read-only; live inventory, sales, and budgets are unchanged.",
            f"Budget assumed: {snapshot.currency} {sim_total_budget} "
            f"(minimum cash reserve {snapshot.currency} {sim_reserve}, "
            f"spendable {snapshot.currency} {sim_spendable}).",
        ]
        if payload.demand_multiplier != Decimal("1.00"):
            assumptions.append(
                f"Global demand multiplier applied: {payload.demand_multiplier}x "
                f"over a {payload.horizon_days}-day planning horizon."
            )

        # Build simulated supplier price lookup
        price_override_map: dict[tuple[uuid.UUID, uuid.UUID | None], Decimal] = {}
        for ov in payload.supplier_price_overrides:
            price_override_map[(ov.product_id, ov.supplier_id)] = ov.unit_cost
            assumptions.append(
                f"Supplier price override applied for product {ov.product_id}: "
                f"{snapshot.currency} {ov.unit_cost}/unit."
            )

        # Compute simulated demand & adjusted target shortage per product
        analytics_by_pid = {pa.product_id: pa for pa in analytics.products}
        sim_daily_demand_by_pid: dict[uuid.UUID, float] = {}
        sim_shortage_by_pid: dict[uuid.UUID, int] = {}
        effective_price_by_pid: dict[uuid.UUID, Decimal] = {}
        discount_by_pid: dict[uuid.UUID, Decimal] = {}

        for prod in snapshot.products:
            pa = analytics_by_pid[prod.product_id]
            disc_pct = payload.discount_percentages.get(prod.product_id, Decimal("0.00"))
            disc_pct = max(Decimal("0.00"), min(Decimal("80.00"), disc_pct))
            discount_by_pid[prod.product_id] = disc_pct
            eff_price = (
                prod.selling_price * (Decimal("100.00") - disc_pct) / Decimal("100.00")
            ).quantize(Decimal("0.01"))
            effective_price_by_pid[prod.product_id] = eff_price

            base_demand = pa.daily_demand_estimate
            if prod.product_id in payload.demand_overrides:
                sim_daily = float(max(Decimal("0.00"), payload.demand_overrides[prod.product_id]))
                assumptions.append(
                    f"Custom daily demand override for {prod.name}: {sim_daily:.2f} units/day."
                )
            else:
                # Conservative 0.5x promotional lift assumption per 100% discount
                promo_lift = Decimal("1.00") + (disc_pct / Decimal("100.00")) * Decimal("0.50")
                sim_daily = round(
                    base_demand * float(payload.demand_multiplier) * float(promo_lift),
                    3,
                )
                if disc_pct > Decimal("0.00"):
                    assumptions.append(
                        f"Applied {disc_pct}% discount on {prod.name} "
                        f"(effective price {snapshot.currency} {eff_price}, "
                        f"assumed {float(promo_lift):.2f}x demand lift)."
                    )
            if pa.is_demand_fallback:
                assumptions.append(
                    f"{prod.name} has no historical sales; baseline uses target-stock fallback."
                )

            sim_daily_demand_by_pid[prod.product_id] = sim_daily
            # Scale target stock if demand multiplier != 1.00 or demand_override supplied
            if (
                payload.demand_multiplier != Decimal("1.00")
                or prod.product_id in payload.demand_overrides
            ):
                scaled_target = max(
                    prod.target_stock,
                    int(round(sim_daily * payload.horizon_days)),
                )
                sim_shortage_by_pid[prod.product_id] = max(0, scaled_target - prod.sellable_stock)
            else:
                sim_shortage_by_pid[prod.product_id] = prod.shortage_to_target

        # Build simulated optimizer inputs
        sim_candidates: list[ProcurementItemInput] = []
        for item in analytics.candidate_procurement_items:
            override_cost = price_override_map.get(
                (item.product_id, item.supplier_id)
            ) or price_override_map.get((item.product_id, None))
            unit_cost = override_cost if override_cost is not None else item.unit_cost
            priority = payload.product_priorities.get(item.product_id, item.priority_score)
            if item.product_id in payload.product_priorities:
                assumptions.append(
                    f"Custom priority override for {item.product_name}: {priority:.2f}."
                )
            shortage = sim_shortage_by_pid.get(item.product_id, item.shortage)
            if shortage <= 0:
                continue
            sim_candidates.append(
                item.model_copy(
                    update={
                        "unit_cost": unit_cost,
                        "priority_score": max(0.1, float(priority)),
                        "shortage": shortage,
                    }
                )
            )

        simulated_plan = OptimizerService.optimize_procurement(
            ProcurementOptimizationRequest(
                total_budget=sim_total_budget,
                minimum_cash_reserve=sim_reserve,
                spendable_budget=sim_spendable,
                items=sim_candidates,
            )
        )

        purchased_by_pid: dict[uuid.UUID, int] = {}
        for rec in simulated_plan.recommended_items:
            purchased_by_pid[rec.product_id] = (
                purchased_by_pid.get(rec.product_id, 0) + rec.recommended_qty
            )

        projections: list[SimulationProductProjection] = []
        stockout_risks: list[str] = []
        for prod in snapshot.products:
            buy_qty = purchased_by_pid.get(prod.product_id, 0)
            post_stock = prod.sellable_stock + buy_qty
            daily = sim_daily_demand_by_pid.get(prod.product_id, 0.0)
            coverage = round(post_stock / daily, 2) if daily > 0.0 else None

            if coverage is not None and coverage < 3.0:
                risk = "high"
                stockout_risks.append(
                    f"{prod.name}: high stockout risk ({coverage} days cover after planned order)."
                )
            elif coverage is not None and coverage < float(payload.horizon_days) / 2.0:
                risk = "medium"
                stockout_risks.append(
                    f"{prod.name}: moderate stockout risk ({coverage} days cover vs "
                    f"{payload.horizon_days}-day horizon)."
                )
            else:
                risk = "low"

            projections.append(
                SimulationProductProjection(
                    product_id=prod.product_id,
                    product_name=prod.name,
                    current_stock=prod.sellable_stock,
                    recommended_purchase_qty=buy_qty,
                    projected_post_order_stock=post_stock,
                    simulated_daily_demand=daily,
                    estimated_stock_coverage_days=coverage,
                    stockout_risk=risk,  # type: ignore[arg-type]
                    effective_selling_price=effective_price_by_pid[prod.product_id],
                    applied_discount_pct=discount_by_pid[prod.product_id],
                )
            )

        spending_comparison = SpendingComparison(
            baseline_spend=baseline_plan.total_spend,
            simulated_spend=simulated_plan.total_spend,
            spend_delta=(simulated_plan.total_spend - baseline_plan.total_spend).quantize(
                Decimal("0.01")
            ),
            baseline_remaining_budget=baseline_plan.remaining_spendable_budget,
            simulated_remaining_budget=simulated_plan.remaining_spendable_budget,
            simulated_remaining_total_cash=simulated_plan.remaining_total_cash,
        )

        deduped_assumptions = list(dict.fromkeys(assumptions))
        output_summary = {
            "baseline_plan": baseline_plan.model_dump(mode="json"),
            "simulated_plan": simulated_plan.model_dump(mode="json"),
            "spending_comparison": spending_comparison.model_dump(mode="json"),
            "product_projections": [p.model_dump(mode="json") for p in projections],
            "stockout_risks": stockout_risks,
            "assumptions": deduped_assumptions,
        }

        sim_record = SimulationRun(
            shop_id=shop_id,
            name=payload.name.strip(),
            input_parameters=payload.model_dump(mode="json"),
            output_summary=output_summary,
            created_by=actor_user_id,
        )
        db.add(sim_record)
        db.commit()
        db.refresh(sim_record)

        return cls._to_response(sim_record)

    @staticmethod
    def _to_response(record: SimulationRun) -> SimulationResponse:
        out = record.output_summary
        return SimulationResponse(
            id=record.id,
            shop_id=record.shop_id,
            name=record.name,
            baseline_plan=out["baseline_plan"],
            simulated_plan=out["simulated_plan"],
            spending_comparison=out["spending_comparison"],
            product_projections=out["product_projections"],
            stockout_risks=out["stockout_risks"],
            assumptions=out["assumptions"],
            created_at=record.created_at,
        )

    @classmethod
    def list_simulations(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        limit: int = 50,
    ) -> list[SimulationResponse]:
        """List saved non-mutating simulation runs for a shop."""
        stmt = (
            select(SimulationRun)
            .where(SimulationRun.shop_id == shop_id)
            .order_by(SimulationRun.created_at.desc())
            .limit(limit)
        )
        records = list(db.scalars(stmt).all())
        return [cls._to_response(r) for r in records]
