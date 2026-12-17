"""Integration tests for non-mutating Business Decision Lab simulations."""

import uuid
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import make_supabase_jwt
from tests.test_langgraph_analyses import _seed_kirana_via_api


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}


def test_simulation_what_if_overrides_and_strict_non_mutation(client: TestClient) -> None:
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    shop_id, product_ids = _seed_kirana_via_api(client, headers_a)

    # Capture pre-simulation live DB state
    inv_before = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers_a).json()
    budget_before = client.get(f"/api/v1/shops/{shop_id}/budget", headers=headers_a).json()
    products_before = client.get(f"/api/v1/shops/{shop_id}/products", headers=headers_a).json()
    expenses_before = client.get(f"/api/v1/shops/{shop_id}/expenses", headers=headers_a).json()

    # Run what-if simulation: lower budget (3500, reserve 500 -> spendable 3000),
    # higher Rice priority, supplier price override on Oil, 1.5x demand, 15% discount on Biscuits
    sim_resp = client.post(
        f"/api/v1/shops/{shop_id}/simulations",
        json={
            "name": "Festival Week Tight Budget",
            "total_budget": "3500.00",
            "minimum_cash_reserve": "500.00",
            "product_priorities": {product_ids["rice"]: 20.0},
            "supplier_price_overrides": [{"product_id": product_ids["oil"], "unit_cost": "175.00"}],
            "demand_multiplier": "1.50",
            "discount_percentages": {product_ids["biscuits"]: "15.00"},
            "horizon_days": 14,
        },
        headers=headers_a,
    )
    assert sim_resp.status_code == 200
    sim = sim_resp.json()

    assert sim["name"] == "Festival Week Tight Budget"
    assert sim["simulated_plan"]["feasible"] is True
    assert Decimal(sim["simulated_plan"]["total_spend"]) <= Decimal("3000.00")
    assert Decimal(sim["simulated_plan"]["remaining_total_cash"]) >= Decimal("500.00")

    comp = sim["spending_comparison"]
    assert Decimal(comp["simulated_spend"]) == Decimal(sim["simulated_plan"]["total_spend"])
    assert Decimal(comp["baseline_spend"]) == Decimal(sim["baseline_plan"]["total_spend"])
    assert Decimal(comp["spend_delta"]) == Decimal(comp["simulated_spend"]) - Decimal(
        comp["baseline_spend"]
    )

    proj_by_pid = {p["product_id"]: p for p in sim["product_projections"]}
    biscuits_proj = proj_by_pid[product_ids["biscuits"]]
    assert Decimal(biscuits_proj["applied_discount_pct"]) == Decimal("15.00")
    assert Decimal(biscuits_proj["effective_selling_price"]) == Decimal("21.25")
    assert len(sim["assumptions"]) >= 3

    # Live inventory, budget, product prices, and expenses MUST NOT change
    inv_after = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers_a).json()
    budget_after = client.get(f"/api/v1/shops/{shop_id}/budget", headers=headers_a).json()
    products_after = client.get(f"/api/v1/shops/{shop_id}/products", headers=headers_a).json()
    expenses_after = client.get(f"/api/v1/shops/{shop_id}/expenses", headers=headers_a).json()

    assert inv_after == inv_before
    assert budget_after == budget_before
    assert products_after == products_before
    assert expenses_after == expenses_before

    # List saved simulations and verify shop isolation
    listed = client.get(f"/api/v1/shops/{shop_id}/simulations", headers=headers_a)
    assert listed.status_code == 200
    assert [s["id"] for s in listed.json()] == [sim["id"]]
    assert client.get(f"/api/v1/shops/{shop_id}/simulations", headers=headers_b).status_code == 403
