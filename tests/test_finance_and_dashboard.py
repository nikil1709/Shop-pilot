"""Integration tests for expenses, budgets, finance summaries, warnings, and dashboard."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import make_supabase_jwt


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}


def _create_shop(client: TestClient, headers: dict[str, str], name: str = "Kaveri Mart") -> str:
    resp = client.post(
        "/api/v1/shops",
        json={"name": name, "shop_type": "grocery"},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_finance_separates_revenue_profit_expenses_and_spendable_budget(
    client: TestClient,
) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)
    today = datetime.now(UTC).date()

    # Create product & batch: 20 units @ cost 50.00, selling price 65.00
    rice = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Rice",
            "selling_price": "65.00",
            "reorder_threshold": 15,
            "target_stock": 25,
        },
        headers=headers,
    ).json()

    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": rice["id"],
            "batch_code": "R-01",
            "received_quantity": 20,
            "unit_cost": "50.00",
        },
        headers=headers,
    )

    # Sell 10 units -> revenue = 650.00, COGS = 500.00, gross_profit = 150.00
    sale_ok = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": rice["id"], "quantity": 10}]},
        headers=headers,
    )
    assert sale_ok.status_code == 201

    # Create and reverse another sale -> must NOT affect revenue/COGS/profit
    sale_rev = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": rice["id"], "quantity": 2}]},
        headers=headers,
    ).json()
    client.post(f"/api/v1/shops/{shop_id}/sales/{sale_rev['id']}/reverse", headers=headers)

    # Record operating expenses (100 + 25 = 125.00), with idempotency replay check
    exp1 = client.post(
        f"/api/v1/shops/{shop_id}/expenses",
        json={
            "category": "Rent",
            "description": "Shop rent share",
            "amount": "100.00",
            "expense_date": today.isoformat(),
        },
        headers={**headers, "Idempotency-Key": "exp-rent-1"},
    )
    assert exp1.status_code == 201
    exp1_replay = client.post(
        f"/api/v1/shops/{shop_id}/expenses",
        json={
            "category": "Rent",
            "description": "Shop rent share",
            "amount": "100.00",
            "expense_date": today.isoformat(),
        },
        headers={**headers, "Idempotency-Key": "exp-rent-1"},
    )
    assert exp1_replay.status_code == 201
    assert exp1_replay.json()["id"] == exp1.json()["id"]

    client.post(
        f"/api/v1/shops/{shop_id}/expenses",
        json={
            "category": "Utilities",
            "description": "Electricity",
            "amount": "25.00",
            "expense_date": today.isoformat(),
        },
        headers=headers,
    )

    # Configure budget ₹5,000 with ₹500 cash reserve -> ₹4,500 spendable
    budget_resp = client.put(
        f"/api/v1/shops/{shop_id}/budget",
        json={
            "period_start": today.replace(day=1).isoformat(),
            "period_end": (today + timedelta(days=15)).isoformat(),
            "total_budget": "5000.00",
            "minimum_cash_reserve": "500.00",
        },
        headers=headers,
    )
    assert budget_resp.status_code == 200
    assert Decimal(budget_resp.json()["spendable_procurement_budget"]) == Decimal("4500.00")

    summary = client.get(f"/api/v1/shops/{shop_id}/finance/summary", headers=headers).json()
    assert Decimal(summary["revenue"]) == Decimal("650.00")
    assert Decimal(summary["cogs"]) == Decimal("500.00")
    assert Decimal(summary["gross_profit"]) == Decimal("150.00")
    assert Decimal(summary["operating_expenses"]) == Decimal("125.00")
    assert Decimal(summary["estimated_net_profit"]) == Decimal("25.00")
    assert Decimal(summary["total_budget"]) == Decimal("5000.00")
    assert Decimal(summary["minimum_cash_reserve"]) == Decimal("500.00")
    assert Decimal(summary["spendable_procurement_budget"]) == Decimal("4500.00")
    # Rice has 10 remaining <= reorder_threshold 15 -> warning present
    assert any("Rice is low on stock" in w for w in summary["warnings"])


def test_budget_below_reserve_net_loss_and_dashboard_kpis(client: TestClient) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)
    today = datetime.now(UTC).date()

    # Before budget is set, finance summary reports unconfigured budget warning
    unconfigured = client.get(f"/api/v1/shops/{shop_id}/finance/summary", headers=headers).json()
    assert unconfigured["budget_configured"] is False
    assert Decimal(unconfigured["spendable_procurement_budget"]) == Decimal("0.00")
    assert any("No active purchasing budget" in w for w in unconfigured["warnings"])

    # Set budget lower than cash reserve -> spendable stays 0.00 + warning
    client.put(
        f"/api/v1/shops/{shop_id}/budget",
        json={
            "period_start": today.replace(day=1).isoformat(),
            "period_end": (today + timedelta(days=10)).isoformat(),
            "total_budget": "400.00",
            "minimum_cash_reserve": "500.00",
        },
        headers=headers,
    )

    # Record expense with zero sales -> negative net profit warning
    client.post(
        f"/api/v1/shops/{shop_id}/expenses",
        json={
            "category": "transport",
            "description": "Delivery van",
            "amount": "200.00",
            "expense_date": today.isoformat(),
        },
        headers=headers,
    )

    # Add expiring milk batch (3 units @ 25.00, expires in 2 days)
    milk = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "MILK-01",
            "name": "Milk",
            "selling_price": "30.00",
            "reorder_threshold": 10,
            "target_stock": 30,
        },
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": milk["id"],
            "batch_code": "M-EXP",
            "received_quantity": 3,
            "unit_cost": "25.00",
            "expiry_date": (today + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )

    dash_resp = client.get(f"/api/v1/shops/{shop_id}/dashboard", headers=headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()

    fin = dash["finance_summary"]
    assert Decimal(fin["estimated_net_profit"]) == Decimal("-200.00")
    assert Decimal(fin["spendable_procurement_budget"]) == Decimal("0.00")
    assert any("below minimum cash reserve" in w for w in fin["warnings"])
    assert any("estimated net loss" in w for w in fin["warnings"])
    assert any("expiring within 7 days" in w for w in fin["warnings"])

    kpis = dash["inventory_kpis"]
    assert kpis["active_products_count"] == 1
    assert kpis["low_stock_products_count"] == 1
    assert kpis["expiring_soon_products_count"] == 1
    assert Decimal(kpis["total_inventory_cost_value"]) == Decimal("75.00")
    assert len(dash["expiring_soon_batches"]) == 1


def test_finance_and_dashboard_enforce_shop_isolation(client: TestClient) -> None:
    headers_a = _auth_headers(uuid.uuid4())
    headers_b = _auth_headers(uuid.uuid4())
    shop_a = _create_shop(client, headers_a, "Shop A")

    assert (
        client.get(f"/api/v1/shops/{shop_a}/finance/summary", headers=headers_b).status_code == 403
    )
    assert client.get(f"/api/v1/shops/{shop_a}/dashboard", headers=headers_b).status_code == 403
    assert client.get(f"/api/v1/shops/{shop_a}/expenses", headers=headers_b).status_code == 403
    assert (
        client.put(
            f"/api/v1/shops/{shop_a}/budget",
            json={
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
                "total_budget": "1000.00",
                "minimum_cash_reserve": "100.00",
            },
            headers=headers_b,
        ).status_code
        == 403
    )
