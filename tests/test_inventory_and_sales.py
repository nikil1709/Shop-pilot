"""Integration tests for catalog, FEFO inventory, expiry logic, sales, and reversals."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from tests.conftest import make_supabase_jwt


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}


def _create_shop(client: TestClient, headers: dict[str, str], name: str = "Sri Kirana") -> str:
    resp = client.post(
        "/api/v1/shops",
        json={"name": name, "shop_type": "kirana"},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_product_creation_validation_and_duplicate_sku(client: TestClient) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)

    # Invalid negative selling price rejected by Pydantic
    bad_resp = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Ponni Rice",
            "selling_price": "-10.00",
        },
        headers=headers,
    )
    assert bad_resp.status_code == 422

    # Valid product creation
    ok_resp = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Ponni Rice",
            "category": "staples",
            "unit": "kg",
            "selling_price": "65.00",
            "reorder_threshold": 10,
            "target_stock": 25,
        },
        headers=headers,
    )
    assert ok_resp.status_code == 201
    product = ok_resp.json()
    assert product["sku"] == "RICE-01"
    assert Decimal(product["selling_price"]) == Decimal("65.00")

    # Duplicate SKU within same shop rejected
    dup_resp = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "RICE-01",
            "name": "Another Rice",
            "selling_price": "70.00",
        },
        headers=headers,
    )
    assert dup_resp.status_code == 409


def test_fefo_sale_cogs_profit_and_insufficient_stock_rejection(client: TestClient) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)
    today = datetime.now(UTC).date()

    product = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "MILK-01",
            "name": "Fresh Milk 500ml",
            "category": "dairy",
            "unit": "pack",
            "selling_price": "35.00",
            "reorder_threshold": 10,
            "target_stock": 30,
        },
        headers=headers,
    ).json()
    pid = product["id"]

    # Receive Batch B2 (later expiry, cost 30.00) first, then Batch B1 (earlier expiry, cost 25.00)
    b2 = client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "M-LATER",
            "received_quantity": 5,
            "unit_cost": "30.00",
            "expiry_date": (today + timedelta(days=5)).isoformat(),
        },
        headers=headers,
    )
    assert b2.status_code == 201

    b1 = client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "M-SOON",
            "received_quantity": 2,
            "unit_cost": "25.00",
            "expiry_date": (today + timedelta(days=2)).isoformat(),
        },
        headers=headers,
    )
    assert b1.status_code == 201

    # Sell 4 units: should consume 2 from M-SOON (@25) + 2 from M-LATER (@30)
    sale_resp = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": pid, "quantity": 4}], "payment_method": "upi"},
        headers={**headers, "Idempotency-Key": "sale-req-1"},
    )
    assert sale_resp.status_code == 201
    sale = sale_resp.json()
    assert Decimal(sale["total_revenue"]) == Decimal("140.00")
    assert Decimal(sale["total_cogs"]) == Decimal("110.00")
    assert Decimal(sale["gross_profit"]) == Decimal("30.00")
    assert len(sale["items"]) == 2
    assert sale["items"][0]["batch_id"] == b1.json()["id"]
    assert sale["items"][0]["quantity"] == 2
    assert sale["items"][1]["batch_id"] == b2.json()["id"]
    assert sale["items"][1]["quantity"] == 2

    # Duplicate request with same Idempotency-Key returns same sale without deducting stock again
    replay_resp = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": pid, "quantity": 4}], "payment_method": "upi"},
        headers={**headers, "Idempotency-Key": "sale-req-1"},
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["id"] == sale["id"]

    # Remaining stock must be 3 units (not -1)
    inv = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers).json()
    milk_status = inv["products"][0]
    assert milk_status["sellable_stock"] == 3
    assert milk_status["expiring_soon_stock"] == 3

    # Attempting to sell 4 units when only 3 remain is rejected with 422
    too_much = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": pid, "quantity": 4}]},
        headers=headers,
    )
    assert too_much.status_code == 422

    # Stock remains 3 after rejected sale
    inv_after = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers).json()
    assert inv_after["products"][0]["sellable_stock"] == 3


def test_expiry_aware_stock_excludes_expired_batches_from_sales(client: TestClient) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)
    today = datetime.now(UTC).date()

    product = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "CURD-01",
            "name": "Fresh Curd",
            "selling_price": "40.00",
        },
        headers=headers,
    ).json()
    pid = product["id"]

    # Receive an already-expired batch (5 units) and a fresh batch (2 units)
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "C-EXPIRED",
            "received_quantity": 5,
            "unit_cost": "30.00",
            "expiry_date": (today - timedelta(days=1)).isoformat(),
        },
        headers=headers,
    )
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "C-FRESH",
            "received_quantity": 2,
            "unit_cost": "32.00",
            "expiry_date": (today + timedelta(days=3)).isoformat(),
        },
        headers=headers,
    )

    inv = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers).json()
    curd = inv["products"][0]
    assert curd["sellable_stock"] == 2
    assert curd["expired_stock"] == 5

    # Cannot sell 3 units because the 5 expired units are excluded
    resp = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": pid, "quantity": 3}]},
        headers=headers,
    )
    assert resp.status_code == 422


def test_sale_reversal_restores_stock_and_updates_summary(client: TestClient) -> None:
    headers = _auth_headers(uuid.uuid4())
    shop_id = _create_shop(client, headers)

    product = client.post(
        f"/api/v1/shops/{shop_id}/products",
        json={
            "sku": "OIL-01",
            "name": "Sunflower Oil 1L",
            "selling_price": "150.00",
        },
        headers=headers,
    ).json()
    pid = product["id"]

    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "OIL-B1",
            "received_quantity": 10,
            "unit_cost": "120.00",
        },
        headers={**headers, "Idempotency-Key": "batch-oil-1"},
    )

    # Duplicate batch receipt with same Idempotency-Key does not double-add stock
    client.post(
        f"/api/v1/shops/{shop_id}/inventory/batches",
        json={
            "product_id": pid,
            "batch_code": "OIL-B1",
            "received_quantity": 10,
            "unit_cost": "120.00",
        },
        headers={**headers, "Idempotency-Key": "batch-oil-1"},
    )

    sale = client.post(
        f"/api/v1/shops/{shop_id}/sales",
        json={"items": [{"product_id": pid, "quantity": 3}]},
        headers=headers,
    ).json()

    summary_before = client.get(f"/api/v1/shops/{shop_id}/sales/summary", headers=headers).json()
    assert summary_before["daily"]["sale_count"] == 1
    assert Decimal(summary_before["daily"]["total_revenue"]) == Decimal("450.00")
    assert Decimal(summary_before["daily"]["gross_profit"]) == Decimal("90.00")

    # Reverse sale
    rev = client.post(
        f"/api/v1/shops/{shop_id}/sales/{sale['id']}/reverse",
        json={"reason": "Customer returned unopened packs"},
        headers=headers,
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "reversed"

    # Double reversal is blocked with 409
    rev_again = client.post(
        f"/api/v1/shops/{shop_id}/sales/{sale['id']}/reverse",
        headers=headers,
    )
    assert rev_again.status_code == 409

    # Stock is restored to 10, and summary excludes reversed sale
    inv = client.get(f"/api/v1/shops/{shop_id}/inventory", headers=headers).json()
    assert inv["products"][0]["sellable_stock"] == 10

    summary_after = client.get(f"/api/v1/shops/{shop_id}/sales/summary", headers=headers).json()
    assert summary_after["daily"]["sale_count"] == 0
    assert Decimal(summary_after["daily"]["total_revenue"]) == Decimal("0.00")


def test_stock_movement_non_negative_and_supplier_price_isolation(client: TestClient) -> None:
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = _auth_headers(user_a)
    headers_b = _auth_headers(user_b)

    shop_a = _create_shop(client, headers_a, "Shop A")
    shop_b = _create_shop(client, headers_b, "Shop B")

    prod_a = client.post(
        f"/api/v1/shops/{shop_a}/products",
        json={"sku": "BIS-01", "name": "Biscuits", "selling_price": "20.00"},
        headers=headers_a,
    ).json()

    sup_a = client.post(
        f"/api/v1/shops/{shop_a}/suppliers",
        json={"name": "Metro Wholesale", "lead_time_days": 2},
        headers=headers_a,
    ).json()

    sp = client.put(
        f"/api/v1/shops/{shop_a}/supplier-prices",
        json={
            "product_id": prod_a["id"],
            "supplier_id": sup_a["id"],
            "unit_cost": "15.00",
            "min_order_qty": 10,
            "pack_size": 5,
            "max_stock_limit": 100,
            "is_preferred": True,
        },
        headers=headers_a,
    )
    assert sp.status_code == 200
    assert sp.json()["min_order_qty"] == 10

    batch_a = client.post(
        f"/api/v1/shops/{shop_a}/inventory/batches",
        json={
            "product_id": prod_a["id"],
            "supplier_id": sup_a["id"],
            "batch_code": "BIS-B1",
            "received_quantity": 5,
            "unit_cost": "15.00",
        },
        headers=headers_a,
    ).json()

    # Wastage exceeding remaining stock is rejected
    bad_wastage = client.post(
        f"/api/v1/shops/{shop_a}/stock-movements",
        json={
            "product_id": prod_a["id"],
            "batch_id": batch_a["id"],
            "movement_type": "wastage",
            "quantity_delta": -6,
            "notes": "Damaged packets",
        },
        headers=headers_a,
    )
    assert bad_wastage.status_code == 422

    # Valid wastage of 2 units reduces stock to 3
    ok_wastage = client.post(
        f"/api/v1/shops/{shop_a}/stock-movements",
        json={
            "product_id": prod_a["id"],
            "batch_id": batch_a["id"],
            "movement_type": "wastage",
            "quantity_delta": -2,
            "notes": "Damaged packets",
        },
        headers=headers_a,
    )
    assert ok_wastage.status_code == 201

    inv = client.get(f"/api/v1/shops/{shop_a}/inventory", headers=headers_a).json()
    assert inv["products"][0]["sellable_stock"] == 3

    # User B cannot access Shop A products or link Shop A's product in Shop B
    assert client.get(f"/api/v1/shops/{shop_a}/products", headers=headers_b).status_code == 403
    sup_b = client.post(
        f"/api/v1/shops/{shop_b}/suppliers",
        json={"name": "Local Distributor"},
        headers=headers_b,
    ).json()
    cross_link = client.put(
        f"/api/v1/shops/{shop_b}/supplier-prices",
        json={
            "product_id": prod_a["id"],
            "supplier_id": sup_b["id"],
            "unit_cost": "14.00",
        },
        headers=headers_b,
    )
    assert cross_link.status_code == 404
