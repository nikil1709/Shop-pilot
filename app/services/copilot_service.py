"""Read-only tool-based Business Copilot supporting English and Tamil queries."""

import re
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.agents import (
    BusinessSnapshot,
    CopilotAskRequest,
    CopilotResponse,
    EvidenceItem,
    ProcurementOptimizationRequest,
    ProcurementOptimizationResult,
)
from app.services.adaption_service import AdaptionService
from app.services.analytics_service import AnalyticsReport, AnalyticsService
from app.services.optimizer_service import OptimizerService
from app.services.snapshot_service import SnapshotService

_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")


def detect_language(question: str, requested: str) -> str:
    """Resolve response language ('en' or 'ta') from explicit request or script detection."""
    if requested in ("en", "ta"):
        return requested
    return "ta" if _TAMIL_CHAR_RE.search(question) else "en"


class CopilotService:
    """Read-only assistant answering shop questions from verified database snapshots."""

    @staticmethod
    def _build_deterministic_answer(
        *,
        question: str,
        language: str,
        snapshot: BusinessSnapshot,
        analytics: AnalyticsReport,
        optimization: ProcurementOptimizationResult,
        reduced_budget_opt: ProcurementOptimizationResult,
    ) -> str:
        q_lower = question.lower()
        cur = snapshot.currency
        fin = snapshot.finance

        low_stock = [p for p in snapshot.products if p.needs_reorder]
        expiring = [p for p in snapshot.products if p.expiring_soon_stock > 0]
        overstocked = [p for p in snapshot.products if p.is_overstocked]
        no_sales = [
            p for p in analytics.products if p.is_demand_fallback or p.daily_demand_estimate == 0.0
        ]

        if language == "ta":
            parts: list[str] = [f"{snapshot.shop_name} கடைக்கான சரிபார்க்கப்பட்ட விவரம்:"]
            if low_stock:
                restock_list = ", ".join(
                    f"{p.name} (தற்போது {p.sellable_stock}, இலக்கு {p.target_stock})"
                    for p in low_stock
                )
                parts.append(f"மீண்டும் வாங்க வேண்டிய பொருட்கள்: {restock_list}.")
            if optimization.recommended_items:
                rec_list = ", ".join(
                    f"{item.product_name} x{item.recommended_qty} ({cur} {item.line_cost})"
                    for item in optimization.recommended_items
                )
                parts.append(
                    f"பட்ஜெட்டுக்குள் பரிந்துரைக்கப்படும் கொள்முதல் ({cur} {optimization.total_spend}): "
                    f"{rec_list}."
                )
            parts.append(
                f"இன்று செலவிடக்கூடிய பட்ஜெட்: {cur} {fin.spendable_procurement_budget} "
                f"(குறைந்தபட்ச கையிருப்பு {cur} {fin.minimum_cash_reserve} பாதுகாக்கப்பட்டது)."
            )
            if expiring:
                exp_list = ", ".join(f"{p.name} ({p.expiring_soon_stock} அலகுகள்)" for p in expiring)
                parts.append(f"விரைவில் காலாவதியாகும் பொருட்கள்: {exp_list}.")
            return " ".join(parts)

        # English deterministic answers tailored to question intent
        if "reduce" in q_lower and "budget" in q_lower:
            reduced_cap = (fin.spendable_procurement_budget * Decimal("0.80")).quantize(
                Decimal("0.01")
            )
            items_summary = ", ".join(
                f"{r.product_name} x{r.recommended_qty}"
                for r in reduced_budget_opt.recommended_items
            )
            return (
                f"With your current spendable budget ({cur} {fin.spendable_procurement_budget}), "
                f"feasible spend is {cur} {optimization.total_spend}. If spendable budget is "
                f"reduced by 20% to {cur} {reduced_cap}, feasible spend becomes "
                f"{cur} {reduced_budget_opt.total_spend} covering: "
                f"{items_summary or 'no feasible MOQ packs'}."
            )

        if "spend" in q_lower or "budget" in q_lower or "cash" in q_lower:
            return (
                f"You can spend up to {cur} {fin.spendable_procurement_budget} today on "
                f"procurement (total budget {cur} {fin.total_budget} minus minimum cash reserve "
                f"{cur} {fin.minimum_cash_reserve} and allocated {cur} {fin.allocated_budget}). "
                f"Estimated net profit for the period is {cur} {fin.estimated_net_profit}."
            )

        if "expir" in q_lower:
            if not expiring:
                return (
                    f"No active batches are expiring within the next "
                    f"{snapshot.expiring_within_days} days."
                )
            exp_text = ", ".join(f"{p.name} ({p.expiring_soon_stock} units)" for p in expiring)
            return (
                f"Products approaching expiry within {snapshot.expiring_within_days} days: "
                f"{exp_text}."
            )

        if "low sales" in q_lower or "slow" in q_lower or "overstock" in q_lower:
            low_sales_text = ", ".join(p.name for p in no_sales) if no_sales else "none"
            overstock_text = (
                ", ".join(f"{p.name} ({p.sellable_stock}/{p.target_stock})" for p in overstocked)
                if overstocked
                else "none"
            )
            return (
                f"Products without recent recorded sales: {low_sales_text}. "
                f"Overstocked items: {overstock_text}."
            )

        # Default: restocking & weekly priorities
        restock_text = (
            ", ".join(f"{p.name} ({p.sellable_stock}/{p.target_stock})" for p in low_stock)
            if low_stock
            else "none"
        )
        plan_text = (
            ", ".join(
                f"{r.product_name} x{r.recommended_qty} ({cur} {r.line_cost})"
                for r in optimization.recommended_items
            )
            if optimization.recommended_items
            else "no feasible purchases within current budget"
        )
        return (
            f"Items needing restock: {restock_text}. "
            f"Priority feasible purchases within {cur} {fin.spendable_procurement_budget} "
            f"spendable budget: {plan_text} (total {cur} {optimization.total_spend}, "
            f"cash reserve {cur} {fin.minimum_cash_reserve} preserved)."
        )

    @classmethod
    def ask(
        cls,
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: CopilotAskRequest,
        settings: Settings,
        adaption_service: AdaptionService | None = None,
    ) -> CopilotResponse:
        """Answer a shop owner's question strictly using read-only verified shop state."""
        language = detect_language(payload.question, payload.language)
        snapshot = SnapshotService.build_snapshot(db, shop_id=shop_id)
        analytics = AnalyticsService.analyze_snapshot(snapshot)
        fin = snapshot.finance

        optimization = OptimizerService.optimize_procurement(
            ProcurementOptimizationRequest(
                total_budget=fin.total_budget,
                minimum_cash_reserve=fin.minimum_cash_reserve,
                spendable_budget=fin.spendable_procurement_budget,
                items=analytics.candidate_procurement_items,
            )
        )

        # Also evaluate a -20% spendable budget sensitivity check for budget questions
        reduced_spendable = (fin.spendable_procurement_budget * Decimal("0.80")).quantize(
            Decimal("0.01")
        )
        reduced_budget_opt = OptimizerService.optimize_procurement(
            ProcurementOptimizationRequest(
                total_budget=fin.minimum_cash_reserve + reduced_spendable,
                minimum_cash_reserve=fin.minimum_cash_reserve,
                spendable_budget=reduced_spendable,
                items=analytics.candidate_procurement_items,
            )
        )

        facts_used: list[EvidenceItem] = [
            EvidenceItem(
                entity_type="finance_summary",
                entity_id=str(shop_id),
                fact=(
                    f"spendable_budget={fin.spendable_procurement_budget}, "
                    f"minimum_cash_reserve={fin.minimum_cash_reserve}, "
                    f"net_profit={fin.estimated_net_profit}"
                ),
            )
        ]
        for prod in snapshot.products:
            facts_used.append(
                EvidenceItem(
                    entity_type="product",
                    entity_id=str(prod.product_id),
                    fact=(
                        f"{prod.name}: sellable={prod.sellable_stock}, "
                        f"target={prod.target_stock}, expiring_soon={prod.expiring_soon_stock}"
                    ),
                )
            )

        verified_context = {
            "shop_name": snapshot.shop_name,
            "currency": snapshot.currency,
            "finance": fin.model_dump(mode="json"),
            "products": [
                {
                    "name": p.name,
                    "sellable_stock": p.sellable_stock,
                    "target_stock": p.target_stock,
                    "shortage": p.shortage_to_target,
                    "expiring_soon_stock": p.expiring_soon_stock,
                    "is_overstocked": p.is_overstocked,
                }
                for p in snapshot.products
            ],
            "recommended_plan": optimization.model_dump(mode="json"),
            "reduced_20pct_budget_plan": reduced_budget_opt.model_dump(mode="json"),
            "missing_data": analytics.missing_data_notes,
        }

        provider = adaption_service or (
            AdaptionService(settings) if settings.adaption_configured else None
        )
        llm_answer: str | None = None
        provider_name = "deterministic"
        if provider is not None and provider.is_available:
            llm_answer = provider.generate_copilot_answer(
                question=payload.question,
                language=language,
                verified_context=verified_context,
            )
            if llm_answer is not None:
                provider_name = "adaption"

        answer = llm_answer or cls._build_deterministic_answer(
            question=payload.question,
            language=language,
            snapshot=snapshot,
            analytics=analytics,
            optimization=optimization,
            reduced_budget_opt=reduced_budget_opt,
        )

        return CopilotResponse(
            answer=answer,
            language=language,  # type: ignore[arg-type]
            facts_used=facts_used,
            uncertainty_notes=analytics.missing_data_notes,
            provider=provider_name,
            read_only=True,
        )
