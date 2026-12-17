"""Deterministic Pandas and NumPy business analytics on a verified BusinessSnapshot."""

import uuid
from decimal import Decimal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from app.schemas.agents import BusinessSnapshot, ProcurementItemInput


class ProductAnalytics(BaseModel):
    """Computed deterministic demand, stockout risk, expiry risk, and priority metrics."""

    product_id: uuid.UUID
    sku: str
    name: str
    sellable_stock: int
    target_stock: int
    shortage_to_target: int
    excess_over_target: int
    expiring_soon_stock: int
    expired_stock: int
    daily_demand_estimate: float
    forecast_method: str
    is_demand_fallback: bool
    days_of_cover: float | None
    gross_margin_ratio: float
    priority_score: float
    is_overstocked: bool
    needs_reorder: bool
    uncertainty_notes: list[str] = Field(default_factory=list)


class AnalyticsReport(BaseModel):
    """Aggregate deterministic business metrics across a shop snapshot."""

    products: list[ProductAnalytics]
    total_shortage_units: int
    total_proposed_spend_unconstrained: Decimal
    total_expiring_soon_units: int
    overstocked_product_ids: list[uuid.UUID]
    candidate_procurement_items: list[ProcurementItemInput]
    missing_data_notes: list[str] = Field(default_factory=list)


class AnalyticsService:
    """Computes reproducible demand, margin, expiry, and priority scores using Pandas/NumPy."""

    @staticmethod
    def analyze_snapshot(snapshot: BusinessSnapshot) -> AnalyticsReport:
        """Analyze products, sales history, and supplier offers deterministically."""
        if not snapshot.products:
            return AnalyticsReport(
                products=[],
                total_shortage_units=0,
                total_proposed_spend_unconstrained=Decimal("0.00"),
                total_expiring_soon_units=0,
                overstocked_product_ids=[],
                candidate_procurement_items=[],
                missing_data_notes=list(snapshot.missing_data),
            )

        history_map = {h.product_id: h for h in snapshot.sales_history}
        offers_by_product: dict[uuid.UUID, list] = {}
        for opt in snapshot.supplier_options:
            offers_by_product.setdefault(opt.product_id, []).append(opt)

        rows = []
        for prod in snapshot.products:
            hist = history_map.get(prod.product_id)
            has_history = bool(hist and hist.has_history)
            if has_history and hist is not None:
                daily_demand = float(hist.daily_avg_units)
                forecast_method = "historical_daily_average"
                is_fallback = False
            else:
                # Conservative fallback when no sales history exists: assume 14-day target cycle
                daily_demand = round(prod.target_stock / 14.0, 3) if prod.target_stock > 0 else 0.0
                forecast_method = "target_stock_cycle_fallback"
                is_fallback = True

            product_offers = sorted(
                offers_by_product.get(prod.product_id, []),
                key=lambda o: (not o.is_preferred, o.unit_cost),
            )
            best_offer = product_offers[0] if product_offers else None
            ref_cost = float(best_offer.unit_cost) if best_offer else 0.0
            sell_price = float(prod.selling_price)
            margin_ratio = (
                max(0.0, (sell_price - ref_cost) / sell_price)
                if sell_price > 0 and best_offer is not None
                else 0.20
            )

            rows.append(
                {
                    "product_id": prod.product_id,
                    "sku": prod.sku,
                    "name": prod.name,
                    "sellable_stock": prod.sellable_stock,
                    "reorder_threshold": prod.reorder_threshold,
                    "target_stock": prod.target_stock,
                    "shortage": prod.shortage_to_target,
                    "excess": prod.excess_over_target,
                    "expiring_soon_stock": prod.expiring_soon_stock,
                    "expired_stock": prod.expired_stock,
                    "daily_demand": daily_demand,
                    "forecast_method": forecast_method,
                    "is_fallback": is_fallback,
                    "margin_ratio": round(margin_ratio, 4),
                    "is_overstocked": prod.is_overstocked,
                    "needs_reorder": prod.needs_reorder,
                    "lead_time_days": best_offer.lead_time_days if best_offer else 2,
                }
            )

        df = pd.DataFrame(rows)
        demand_arr = df["daily_demand"].to_numpy(dtype=float)
        stock_arr = df["sellable_stock"].to_numpy(dtype=float)
        target_arr = np.maximum(df["target_stock"].to_numpy(dtype=float), 1.0)
        shortage_ratio = df["shortage"].to_numpy(dtype=float) / target_arr

        with np.errstate(divide="ignore", invalid="ignore"):
            days_cover = np.where(demand_arr > 0.0, stock_arr / demand_arr, np.nan)

        # Deterministic priority score combining shortage ratio, reorder urgency, and margin
        reorder_boost = np.where(df["needs_reorder"].to_numpy(dtype=bool), 2.0, 0.0)
        critical_stock_boost = np.where(stock_arr <= 5, 1.5, 0.0)
        margin_boost = df["margin_ratio"].to_numpy(dtype=float) * 2.0
        history_boost = np.where(~df["is_fallback"].to_numpy(dtype=bool), 0.5, 0.0)
        priority_arr = np.round(
            np.maximum(
                0.1,
                shortage_ratio * 5.0
                + reorder_boost
                + critical_stock_boost
                + margin_boost
                + history_boost,
            ),
            3,
        )

        product_analytics: list[ProductAnalytics] = []
        candidate_items: list[ProcurementItemInput] = []
        missing_notes = list(snapshot.missing_data)
        overstocked_ids: list[uuid.UUID] = []
        unconstrained_spend = Decimal("0.00")

        for idx, row in df.iterrows():
            pid: uuid.UUID = row["product_id"]
            doc_val = None if np.isnan(days_cover[idx]) else round(float(days_cover[idx]), 2)
            prio = float(priority_arr[idx])
            notes: list[str] = []
            if bool(row["is_fallback"]):
                notes.append(
                    f"No recent sales history for {row['name']}; "
                    f"estimated {row['daily_demand']} units/day via target-stock fallback."
                )

            if bool(row["is_overstocked"]):
                overstocked_ids.append(pid)

            pa = ProductAnalytics(
                product_id=pid,
                sku=str(row["sku"]),
                name=str(row["name"]),
                sellable_stock=int(row["sellable_stock"]),
                target_stock=int(row["target_stock"]),
                shortage_to_target=int(row["shortage"]),
                excess_over_target=int(row["excess"]),
                expiring_soon_stock=int(row["expiring_soon_stock"]),
                expired_stock=int(row["expired_stock"]),
                daily_demand_estimate=float(row["daily_demand"]),
                forecast_method=str(row["forecast_method"]),
                is_demand_fallback=bool(row["is_fallback"]),
                days_of_cover=doc_val,
                gross_margin_ratio=float(row["margin_ratio"]),
                priority_score=prio,
                is_overstocked=bool(row["is_overstocked"]),
                needs_reorder=bool(row["needs_reorder"]),
                uncertainty_notes=notes,
            )
            product_analytics.append(pa)

            if pa.shortage_to_target > 0:
                offers = offers_by_product.get(pid, [])
                if not offers:
                    missing_notes.append(
                        f"Cannot optimize purchase for {pa.name}: no supplier pricing configured."
                    )
                    continue

                # Add cheapest/preferred offer to unconstrained baseline spend
                best = sorted(offers, key=lambda o: (not o.is_preferred, o.unit_cost))[0]
                if best.unit_cost > Decimal("0.00"):
                    unconstrained_spend += (best.unit_cost * pa.shortage_to_target).quantize(
                        Decimal("0.01")
                    )

                reason = (
                    f"Stock {pa.sellable_stock}/{pa.target_stock} "
                    f"(shortage {pa.shortage_to_target}, priority {prio:.2f})"
                )
                for offer in offers:
                    if offer.unit_cost <= Decimal("0.00"):
                        continue
                    candidate_items.append(
                        ProcurementItemInput(
                            product_id=pid,
                            product_name=pa.name,
                            supplier_id=offer.supplier_id,
                            supplier_name=offer.supplier_name,
                            current_stock=pa.sellable_stock,
                            target_stock=pa.target_stock,
                            shortage=pa.shortage_to_target,
                            priority_score=prio,
                            unit_cost=offer.unit_cost,
                            min_order_qty=offer.min_order_qty,
                            pack_size=offer.pack_size,
                            max_stock_limit=offer.max_stock_limit,
                            priority_reason=reason,
                        )
                    )

        return AnalyticsReport(
            products=product_analytics,
            total_shortage_units=int(df["shortage"].sum()),
            total_proposed_spend_unconstrained=unconstrained_spend.quantize(Decimal("0.01")),
            total_expiring_soon_units=int(df["expiring_soon_stock"].sum()),
            overstocked_product_ids=overstocked_ids,
            candidate_procurement_items=candidate_items,
            missing_data_notes=sorted(set(missing_notes)),
        )
