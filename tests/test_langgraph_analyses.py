"""Integration tests for LangGraph 6-agent orchestration, partial failure, and /analyses."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.analysis_service import AnalysisService
from tests.conftest import make_supabase_jwt


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}


def _seed_kirana_via_api(client: TestClient, headers: dict[str, str]) -> tuple[str, dict[str, str]]:
    today = datetime.now(UTC).date()
    shop = client.post(
        "/api/v1/shops",
        json={"name": "Anand Kirana", "shop_type": "kirana"},
        headers=headers,
    ).json()
    shop_id = shop["id"]

    rice = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Rice",
            "selling_price": "130.00",
            "reorder_threshold": 10,
            "target_stock": 25,
        },
        headers=headers,
    ).json()
    milk = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "MILK-01",
            "name": "Milk",
            "selling_price": "95.00",
            "reorder_threshold": 10,
            "target_stock": 30,
        },
        headers=headers,
    ).json()
    biscuits = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "BIS-01",
            "name": "Biscuits",
            "selling_price": "25.00",
            "reorder_threshold": 15,
            "target_stock": 40,
        },
        headers=headers,
    ).json()
    oil = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "OIL-01",
            "name": "Cooking oil",
            "selling_price": "220.00",
            "reorder_threshold": 8,
            "target_stock": 20,
        },
        headers=headers,
    ).json()

    sup = client.post(
        f"/api/v1/shops/{shop_id}/suppliers",
        json={"name": "Cauvery Wholesale", "lead_time_days": 1},
        headers=headers,
    ).json()

    for prod_id, cost, moq, pack in [
        (rice["id"], "100.00", 5, 5),
        (milk["id"], "80.00", 6, 3),
        (oil["id"], "190.00", 5, 5),
        (biscuits["id"], "15.00", 10, 10),
    ]:
        client.put(
            f"/api/v1/shops/{shop_id}/supplier-prices",
            json={
                "product_id": prod_id,
                "supplier_id": sup["id"],
                "unit_cost": cost,
                "min_order_qty": moq,
                "pack_size": pack,
                "is_preferred": True,
            },
            headers=headers,
        )

    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": rice["id"],
            "batch_code": "R-1",
            "received_quantity": 5,
            "unit_cost": "100.00",
        },
        headers=headers,
    )
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": milk["id"],
            "batch_code": "M-1",
            "received_quantity": 3,
            "unit_cost": "80.00",
            "expiry_date": (today + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": biscuits["id"],
            "batch_code": "B-1",
            "received_quantity": 80,
            "unit_cost": "15.00",
        },
        headers=headers,
    )
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": oil["id"],
            "batch_code": "O-1",
            "received_quantity": 5,
            "unit_cost": "190.00",
        },
        headers=headers,
    )

    client.put(
        f"/api/v1/shops/{shop_id}/budget",
        json={
            "period_start": today.replace(day=1).isoformat(),
            "period_end": (today + timedelta(days=15)).isoformat(),
            "total_budget": "5000.00",
            "minimum_cash_reserve": "500.00",
        },
        headers=headers,
    )

    return shop_id, {
        "rice": rice["id"],
        "milk": milk["id"],
        "biscuits": biscuits["id"],
        "oil": oil["id"],
    }


def test_full_langgraph_analysis_api_and_non_mutation(client: TestClient) -> None:
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    shop_id, product_ids = _seed_kirana_via_api(client, headers_a)

    start_resp = client.post(f"/api/v1/shops/{shop_id}/analyses", headers=headers_a)
    assert start_resp.status_code == 202
    run = start_resp.json()

    assert run["status"] == "completed"
    assert run["snapshot_hash"]
    agent_names = {f["agent_name"] for f in run["findings"]}
    assert agent_names == {
        "inventory",
        "finance",
        "demand",
        "procurement",
        "marketing",
        "central_manager",
    }

    plan = run["action_plan"]
    assert plan is not None
    assert plan["status"] == "pending_approval"
    assert Decimal(plan["feasible_spend"]) <= Decimal("4500.00")
    assert Decimal(plan["remaining_cash"]) >= Decimal("500.00")
    assert plan["narrative_summary"]

    # Overstocked biscuits must NOT appear in purchase items
    plan_product_ids = {item["product_id"] for item in plan["items"]}
    assert product_ids["biscuits"] not in plan_product_ids

    # Live inventory was NOT mutated before owner approval
    inv = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers_a).json()
    by_sku = {p["sku"]: p["sellable_stock"] for p in inv["products"]}
    assert by_sku == {"RICE-01": 5, "MILK-01": 3, "BIS-01": 80, "OIL-01": 5}

    # Fetch run via GET endpoint and verify cross-shop isolation
    fetched = client.get(f"/api/v1/shops/{shop_id}/analyses/{run['id']}", headers=headers_a)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == run["id"]

    assert client.post(f"/api/v1/shops/{shop_id}/analyses", headers=headers_b).status_code == 403
    assert (
        client.get(
            f"/api/v1/shops/{shop_id}/analyses/{run['id']}",
            headers=headers_b,
        ).status_code
        == 403
    )


def test_partial_agent_failure_and_llm_fallback_produce_safe_plan(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id = uuid.uuid4()
    headers = _auth_headers(user_id)
    shop_id, _ = _seed_kirana_via_api(client, headers)

    def failing_demand(_state):  # type: ignore[no-untyped-def]
        raise RuntimeError("Simulated demand node failure")

    class BrokenExplanationProvider:
        def narrate_action_plan(self, **_kwargs):  # type: ignore[no-untyped-def]
            raise ConnectionError("Simulated Adaption outage")

    settings = Settings(environment="test", agent_timeout_seconds=5, agent_max_retries=1)
    run = AnalysisService.run_analysis(
        db_session,
        shop_id=uuid.UUID(shop_id),
        actor_user_id=user_id,
        settings=settings,
        explanation_provider=BrokenExplanationProvider(),
        node_overrides={"demand": failing_demand},
    )

    assert run.status == "partial_failure"
    assert run.error_summary is not None
    assert "demand failed" in run.error_summary
    assert "explanation_provider failed" in run.error_summary

    by_agent = {f.agent_name: f for f in run.findings}
    assert by_agent["demand"].status == "failed"
    assert by_agent["inventory"].status == "ok"
    assert by_agent["finance"].status == "ok"
    assert run.action_plan is not None
    assert run.action_plan.status == "pending_approval"
    assert Decimal(run.action_plan.feasible_spend) <= Decimal("4500.00")
    assert run.action_plan.narrative_summary
