"""Unit tests for deterministic Pandas/NumPy analytics and OR-Tools optimizer."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.schemas.agents import (
    BusinessSnapshot,
    ProcurementItemInput,
    ProcurementOptimizationRequest,
    SnapshotBatch,
    SnapshotProduct,
    SnapshotProductSalesHistory,
    SnapshotSupplierOption,
)
from app.schemas.finance import FinanceSummaryResponse
from app.services.analytics_service import AnalyticsService
from app.services.optimizer_service import OptimizerService


def _demo_snapshot() -> BusinessSnapshot:
    today = datetime.now(UTC).date()
    rice_id = uuid.uuid4()
    milk_id = uuid.uuid4()
    biscuits_id = uuid.uuid4()
    oil_id = uuid.uuid4()
    sup_id = uuid.uuid4()

    products = [
        SnapshotProduct(
            product_id=rice_id,
            sku="RICE-01",
            name="Rice",
            category="staples",
            unit="bag",
            selling_price=Decimal("130.00"),
            reorder_threshold=10,
            target_stock=25,
            sellable_stock=5,
            expired_stock=0,
            expiring_soon_stock=0,
            shortage_to_target=20,
            excess_over_target=0,
            needs_reorder=True,
            is_overstocked=False,
        ),
        SnapshotProduct(
            product_id=milk_id,
            sku="MILK-01",
            name="Milk",
            category="dairy",
            unit="pack",
            selling_price=Decimal("95.00"),
            reorder_threshold=10,
            target_stock=30,
            sellable_stock=3,
            expired_stock=0,
            expiring_soon_stock=3,
            shortage_to_target=27,
            excess_over_target=0,
            needs_reorder=True,
            is_overstocked=False,
            batches=[
                SnapshotBatch(
                    batch_id=uuid.uuid4(),
                    batch_code="M-EXP",
                    remaining_quantity=3,
                    unit_cost=Decimal("80.00"),
                    expiry_date=today + timedelta(days=2),
                    is_expired=False,
                    days_to_expiry=2,
                )
            ],
        ),
        SnapshotProduct(
            product_id=biscuits_id,
            sku="BIS-01",
            name="Biscuits",
            category="snacks",
            unit="pack",
            selling_price=Decimal("25.00"),
            reorder_threshold=15,
            target_stock=40,
            sellable_stock=80,
            expired_stock=0,
            expiring_soon_stock=0,
            shortage_to_target=0,
            excess_over_target=40,
            needs_reorder=False,
            is_overstocked=True,
        ),
        SnapshotProduct(
            product_id=oil_id,
            sku="OIL-01",
            name="Cooking oil",
            category="staples",
            unit="bottle",
            selling_price=Decimal("220.00"),
            reorder_threshold=8,
            target_stock=20,
            sellable_stock=5,
            expired_stock=0,
            expiring_soon_stock=0,
            shortage_to_target=15,
            excess_over_target=0,
            needs_reorder=True,
            is_overstocked=False,
        ),
    ]

    supplier_options = [
        SnapshotSupplierOption(
            product_id=rice_id,
            supplier_id=sup_id,
            supplier_name="Cauvery Wholesale",
            unit_cost=Decimal("100.00"),
            min_order_qty=5,
            pack_size=5,
            max_stock_limit=40,
            lead_time_days=1,
            is_preferred=True,
        ),
        SnapshotSupplierOption(
            product_id=milk_id,
            supplier_id=sup_id,
            supplier_name="Cauvery Wholesale",
            unit_cost=Decimal("80.00"),
            min_order_qty=6,
            pack_size=3,
            max_stock_limit=35,
            lead_time_days=1,
            is_preferred=True,
        ),
        SnapshotSupplierOption(
            product_id=oil_id,
            supplier_id=sup_id,
            supplier_name="Cauvery Wholesale",
            unit_cost=Decimal("190.00"),
            min_order_qty=5,
            pack_size=5,
            max_stock_limit=30,
            lead_time_days=2,
            is_preferred=True,
        ),
    ]

    # Rice & Milk have sales history; Biscuits & Cooking oil have no history (test fallback)
    sales_history = [
        SnapshotProductSalesHistory(
            product_id=rice_id,
            units_sold_period=30,
            revenue_period=Decimal("3900.00"),
            cogs_period=Decimal("3000.00"),
            daily_avg_units=Decimal("1.000"),
            days_with_sales=15,
            has_history=True,
        ),
        SnapshotProductSalesHistory(
            product_id=milk_id,
            units_sold_period=60,
            revenue_period=Decimal("5700.00"),
            cogs_period=Decimal("4800.00"),
            daily_avg_units=Decimal("2.000"),
            days_with_sales=20,
            has_history=True,
        ),
        SnapshotProductSalesHistory(
            product_id=biscuits_id,
            units_sold_period=0,
            revenue_period=Decimal("0.00"),
            cogs_period=Decimal("0.00"),
            daily_avg_units=Decimal("0.000"),
            days_with_sales=0,
            has_history=False,
        ),
        SnapshotProductSalesHistory(
            product_id=oil_id,
            units_sold_period=0,
            revenue_period=Decimal("0.00"),
            cogs_period=Decimal("0.00"),
            daily_avg_units=Decimal("0.000"),
            days_with_sales=0,
            has_history=False,
        ),
    ]

    finance = FinanceSummaryResponse(
        period_start=today.replace(day=1),
        period_end=today,
        revenue=Decimal("9600.00"),
        cogs=Decimal("7800.00"),
        gross_profit=Decimal("1800.00"),
        operating_expenses=Decimal("400.00"),
        estimated_net_profit=Decimal("1400.00"),
        budget_configured=True,
        total_budget=Decimal("5000.00"),
        minimum_cash_reserve=Decimal("500.00"),
        allocated_budget=Decimal("0.00"),
        spendable_procurement_budget=Decimal("4500.00"),
        warnings=[],
    )

    return BusinessSnapshot(
        snapshot_hash="demo-hash",
        shop_id=uuid.uuid4(),
        shop_name="Demo Kirana",
        shop_type="kirana",
        currency="INR",
        locale="en-IN",
        as_of_date=today,
        expiring_within_days=7,
        sales_history_days=30,
        products=products,
        supplier_options=supplier_options,
        sales_history=sales_history,
        finance=finance,
        missing_data=["no_sales_history_for_BIS-01", "no_sales_history_for_OIL-01"],
    )


def test_analytics_no_history_fallback_and_demo_optimization() -> None:
    snapshot = _demo_snapshot()
    report = AnalyticsService.analyze_snapshot(snapshot)

    by_name = {p.name: p for p in report.products}
    assert by_name["Milk"].forecast_method == "historical_daily_average"
    assert by_name["Milk"].is_demand_fallback is False
    assert by_name["Cooking oil"].forecast_method == "target_stock_cycle_fallback"
    assert by_name["Cooking oil"].is_demand_fallback is True
    assert by_name["Cooking oil"].daily_demand_estimate > 0.0
    assert len(by_name["Cooking oil"].uncertainty_notes) == 1
    assert by_name["Biscuits"].is_overstocked is True

    # Unconstrained proposed spend is ~₹7,010, exceeding ₹4,500 spendable budget
    assert report.total_proposed_spend_unconstrained == Decimal("7010.00")

    opt_result = OptimizerService.optimize_procurement(
        ProcurementOptimizationRequest(
            total_budget=snapshot.finance.total_budget,
            minimum_cash_reserve=snapshot.finance.minimum_cash_reserve,
            spendable_budget=snapshot.finance.spendable_procurement_budget,
            items=report.candidate_procurement_items,
        )
    )

    assert opt_result.feasible is True
    assert opt_result.total_spend <= Decimal("4500.00")
    assert opt_result.remaining_total_cash >= Decimal("500.00")
    assert opt_result.total_spend + opt_result.remaining_total_cash == Decimal("5000.00")

    # Overstocked Biscuits must never be ordered
    ordered_names = {item.product_name for item in opt_result.recommended_items}
    assert "Biscuits" not in ordered_names
    assert len(opt_result.unresolved_shortages) >= 1


def test_optimizer_enforces_integer_pack_sizes_moq_and_max_stock() -> None:
    pid = uuid.uuid4()
    sid = uuid.uuid4()
    req = ProcurementOptimizationRequest(
        total_budget=Decimal("2000.00"),
        minimum_cash_reserve=Decimal("500.00"),
        spendable_budget=Decimal("1500.00"),
        items=[
            ProcurementItemInput(
                product_id=pid,
                product_name="Dairy Pack",
                supplier_id=sid,
                supplier_name="Milk Co",
                current_stock=2,
                target_stock=20,
                shortage=18,
                priority_score=8.0,
                unit_cost=Decimal("50.00"),
                min_order_qty=12,
                pack_size=6,
                max_stock_limit=20,
                priority_reason="Critical low stock",
            )
        ],
    )
    res = OptimizerService.optimize_procurement(req)

    assert res.feasible is True
    assert len(res.recommended_items) == 1
    item = res.recommended_items[0]
    assert item.recommended_qty % 6 == 0
    assert item.recommended_qty >= 12
    assert item.recommended_qty == 18
    assert item.packs_ordered == 3
    assert item.post_order_stock <= 20
    assert res.total_spend == Decimal("900.00")
    assert res.remaining_total_cash == Decimal("1100.00")


def test_optimizer_explains_infeasible_budget_and_preserves_reserve() -> None:
    pid = uuid.uuid4()
    sid = uuid.uuid4()
    # Zero spendable budget (total == reserve)
    res_zero = OptimizerService.optimize_procurement(
        ProcurementOptimizationRequest(
            total_budget=Decimal("500.00"),
            minimum_cash_reserve=Decimal("500.00"),
            spendable_budget=Decimal("0.00"),
            items=[
                ProcurementItemInput(
                    product_id=pid,
                    product_name="Rice",
                    supplier_id=sid,
                    supplier_name="Supplier",
                    current_stock=0,
                    target_stock=10,
                    shortage=10,
                    priority_score=5.0,
                    unit_cost=Decimal("60.00"),
                    min_order_qty=5,
                    pack_size=5,
                    priority_reason="Out of stock",
                )
            ],
        )
    )
    assert res_zero.feasible is False
    assert res_zero.status == "infeasible"
    assert res_zero.recommended_items == []
    assert res_zero.remaining_total_cash == Decimal("500.00")
    assert res_zero.infeasibility_reason is not None

    # Spendable budget too small for cheapest MOQ pack (spendable 100 < MOQ 5 * 60 = 300)
    res_small = OptimizerService.optimize_procurement(
        ProcurementOptimizationRequest(
            total_budget=Decimal("600.00"),
            minimum_cash_reserve=Decimal("500.00"),
            spendable_budget=Decimal("100.00"),
            items=[
                ProcurementItemInput(
                    product_id=pid,
                    product_name="Rice",
                    supplier_id=sid,
                    supplier_name="Supplier",
                    current_stock=0,
                    target_stock=10,
                    shortage=10,
                    priority_score=5.0,
                    unit_cost=Decimal("60.00"),
                    min_order_qty=5,
                    pack_size=5,
                    priority_reason="Out of stock",
                )
            ],
        )
    )
    assert res_small.feasible is False
    assert res_small.status == "infeasible"
    assert res_small.recommended_items == []
    assert res_small.infeasibility_reason is not None
