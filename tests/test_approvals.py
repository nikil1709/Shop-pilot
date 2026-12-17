"""Integration tests for recommendations, owner approvals, execution, and audit trails."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import make_supabase_jwt
from tests.test_langgraph_analyses import _seed_kirana_via_api


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}


def test_partial_and_full_approval_execution_idempotency_and_roles(
    client: TestClient,
) -> None:
    owner_id = uuid.uuid4()
    manager_id = uuid.uuid4()
    outsider_id = uuid.uuid4()
    owner_headers = _auth_headers(owner_id)
    manager_headers = _auth_headers(manager_id)
    outsider_headers = _auth_headers(outsider_id)

    shop_id, _ = _seed_kirana_via_api(client, owner_headers)

    # Add a manager to verify only owner can approve/reject action plans
    client.post(
        f"/api/v1/shops/{shop_id}/members",
        json={"user_id": str(manager_id), "role": "manager"},
        headers=owner_headers,
    )

    run = client.post(f"/api/v1/shops/{shop_id}/analyses", headers=owner_headers).json()
    plan = run["action_plan"]
    plan_id = plan["id"]
    assert len(plan["items"]) >= 2

    recs = client.get(
        f"/api/v1/shops/{shop_id}/recommendations",
        params={"agent_run_id": run["id"]},
        headers=manager_headers,
    )
    assert recs.status_code == 200
    assert len(recs.json()) >= 2

    # Manager and outsider cannot approve
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
            json={},
            headers=manager_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
            json={},
            headers=outsider_headers,
        ).status_code
        == 403
    )

    # Owner approves only the first item with Idempotency-Key
    first_item = plan["items"][0]
    first_cost = Decimal(first_item["line_cost"])
    part_resp = client.post(
        f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
        json={"item_ids": [first_item["id"]], "reason": "Approve top priority item first"},
        headers={**owner_headers, "Idempotency-Key": "approve-item-1"},
    )
    assert part_resp.status_code == 200
    part_plan = part_resp.json()
    assert part_plan["status"] == "partially_approved"
    assert part_plan["items"][0]["status"] == "executed"
    assert (
        part_plan["items"][0]["execution_result"]["received_quantity"]
        == (first_item["recommended_qty"])
    )

    # Idempotent replay does not double-execute or double-allocate budget
    replay_resp = client.post(
        f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
        json={"item_ids": [first_item["id"]]},
        headers={**owner_headers, "Idempotency-Key": "approve-item-1"},
    )
    assert replay_resp.status_code == 200
    budget_mid = client.get(f"/api/v1/shops/{shop_id}/budget", headers=owner_headers).json()
    assert Decimal(budget_mid["allocated_amount"]) == first_cost

    # Approve remaining pending items -> plan transitions to executed
    full_resp = client.post(
        f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
        json={"reason": "Approve remaining items"},
        headers={**owner_headers, "Idempotency-Key": "approve-remaining"},
    )
    assert full_resp.status_code == 200
    full_plan = full_resp.json()
    assert full_plan["status"] == "executed"
    assert all(item["status"] == "executed" for item in full_plan["items"])

    budget_after = client.get(f"/api/v1/shops/{shop_id}/budget", headers=owner_headers).json()
    expected_total_alloc = sum(Decimal(i["line_cost"]) for i in full_plan["items"])
    assert Decimal(budget_after["allocated_amount"]) == expected_total_alloc
    assert Decimal(budget_after["spendable_procurement_budget"]) >= Decimal("0.00")

    # Re-approving an already executed plan returns 409
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/action-plans/{plan_id}/approve",
            json={},
            headers=owner_headers,
        ).status_code
        == 409
    )


def test_rejection_and_budget_shrink_guard_on_approval(client: TestClient) -> None:
    owner_id = uuid.uuid4()
    headers = _auth_headers(owner_id)
    today = datetime.now(UTC).date()
    shop_id, _ = _seed_kirana_via_api(client, headers)

    # Run 1: reject plan
    run1 = client.post(f"/api/v1/shops/{shop_id}/analyses", headers=headers).json()
    plan1_id = run1["action_plan"]["id"]

    rej = client.post(
        f"/api/v1/shops/{shop_id}/action-plans/{plan1_id}/reject",
        json={"reason": "Supplier price will drop tomorrow"},
        headers=headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    assert all(i["status"] == "rejected" for i in rej.json()["items"])

    # Cannot approve a rejected plan
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/action-plans/{plan1_id}/approve",
            json={},
            headers=headers,
        ).status_code
        == 409
    )

    # Run 2: shrink budget after analysis so approval must fail safely with 422
    run2 = client.post(f"/api/v1/shops/{shop_id}/analyses", headers=headers).json()
    plan2_id = run2["action_plan"]["id"]

    client.put(
        f"/api/v1/shops/{shop_id}/budget",
        json={
            "period_start": today.replace(day=1).isoformat(),
            "period_end": (today + timedelta(days=15)).isoformat(),
            "total_budget": "600.00",
            "minimum_cash_reserve": "500.00",
        },
        headers=headers,
    )

    too_expensive = client.post(
        f"/api/v1/shops/{shop_id}/action-plans/{plan2_id}/approve",
        json={},
        headers=headers,
    )
    assert too_expensive.status_code == 422
