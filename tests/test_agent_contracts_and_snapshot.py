"""Tests for Pydantic v2 agent contracts and consistent read-only SnapshotService."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.schemas.agents import (
    AgentFindingContract,
    CopilotResponse,
    ProcurementOptimizationRequest,
)
from app.services.snapshot_service import SnapshotService
from tests.conftest import make_supabase_jwt


def test_agent_and_optimizer_pydantic_contracts() -> None:
    finding = AgentFindingContract(
        agent_name="inventory",
        status="ok",
        summary="Milk is critically low and approaching expiry.",
        confidence=Decimal("0.920"),
    )
    assert finding.agent_name == "inventory"

    with pytest.raises(ValidationError):
        AgentFindingContract(
            agent_name="inventory",
            summary="Invalid confidence",
            confidence=Decimal("1.500"),
        )

    # Optimizer request forbids spendable_budget > total_budget - minimum_cash_reserve
    with pytest.raises(ValidationError):
        ProcurementOptimizationRequest(
            total_budget=Decimal("5000.00"),
            minimum_cash_reserve=Decimal("500.00"),
            spendable_budget=Decimal("4600.00"),
            items=[],
        )

    copilot = CopilotResponse(answer="Restock Rice and Milk.", language="en")
    assert copilot.read_only is True


def test_snapshot_service_builds_deterministic_consistent_snapshot(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = {"Authorization": f"Bearer {make_supabase_jwt(uuid.uuid4())}"}
    today = datetime.now(UTC).date()

    shop = client.post(
        "/api/v1/shops",
        json={"name": "Meenakshi Kirana", "shop_type": "kirana"},
        headers=headers,
    ).json()
    shop_id = uuid.UUID(shop["id"])

    # Rice: low stock, has sales history and supplier price
    rice = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Rice",
            "selling_price": "65.00",
            "reorder_threshold": 10,
            "target_stock": 25,
        },
        headers=headers,
    ).json()
    # Milk: expiring soon
    milk = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "MILK-01",
            "name": "Milk",
            "selling_price": "32.00",
            "reorder_threshold": 10,
            "target_stock": 30,
        },
        headers=headers,
    ).json()
    # Biscuits: overstocked (80 vs target 40), no sales history, no supplier price
    biscuits = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "BIS-01",
            "name": "Biscuits",
            "selling_price": "20.00",
            "reorder_threshold": 15,
            "target_stock": 40,
        },
        headers=headers,
    ).json()

    supplier = client.post(
        f"/api/v1/shops/{shop_id}/suppliers",
        json={"name": "Cauvery Wholesale", "lead_time_days": 1},
        headers=headers,
    ).json()
    client.put(
        f"/api/v1/shops/{shop_id}/supplier-prices",
        json={
            "product_id": rice["id"],
            "supplier_id": supplier["id"],
            "unit_cost": "50.00",
            "min_order_qty": 5,
            "pack_size": 5,
            "is_preferred": True,
        },
        headers=headers,
    )

    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": rice["id"],
            "batch_code": "R-1",
            "received_quantity": 10,
            "unit_cost": "50.00",
        },
        headers=headers,
    )
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": milk["id"],
            "batch_code": "M-1",
            "received_quantity": 3,
            "unit_cost": "25.00",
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

    # Sell 5 Rice units so Rice has verified sales history and 5 units left
    client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": rice["id"], "quantity": 5}]},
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

    snap1 = SnapshotService.build_snapshot(db_session, shop_id=shop_id, as_of_date=today)
    snap2 = SnapshotService.build_snapshot(db_session, shop_id=shop_id, as_of_date=today)

    assert snap1.snapshot_hash == snap2.snapshot_hash
    assert Decimal(snap1.finance.spendable_procurement_budget) == Decimal("4500.00")

    by_sku = {p.sku: p for p in snap1.products}
    assert by_sku["RICE-01"].sellable_stock == 5
    assert by_sku["RICE-01"].shortage_to_target == 20
    assert by_sku["MILK-01"].expiring_soon_stock == 3
    assert by_sku["BIS-01"].is_overstocked is True
    assert by_sku["BIS-01"].excess_over_target == 40

    hist_by_pid = {h.product_id: h for h in snap1.sales_history}
    assert hist_by_pid[uuid.UUID(rice["id"])].has_history is True
    assert hist_by_pid[uuid.UUID(rice["id"])].units_sold_period == 5
    assert hist_by_pid[uuid.UUID(biscuits["id"])].has_history is False

    assert "no_sales_history_for_BIS-01" in snap1.missing_data
    assert "no_supplier_price_for_BIS-01" in snap1.missing_data
    assert "no_active_budget" not in snap1.missing_data
