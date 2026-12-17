"""Tests for Supabase JWT authentication, shop isolation, and role permissions."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import make_supabase_jwt


def test_production_forbids_auth_dev_bypass() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", auth_dev_bypass=True)


def test_unauthenticated_and_invalid_tokens_return_401(client: TestClient) -> None:
    resp_missing = client.get("/api/v1/shops")
    assert resp_missing.status_code == 401

    bad_sig_token = make_supabase_jwt(
        uuid.uuid4(),
        secret="wrong-secret-key-32-bytes-minimum",
    )
    resp_bad_sig = client.get(
        "/api/v1/shops",
        headers={"Authorization": f"Bearer {bad_sig_token}"},
    )
    assert resp_bad_sig.status_code == 401

    expired_token = make_supabase_jwt(uuid.uuid4(), expires_delta=timedelta(minutes=-5))
    resp_expired = client.get(
        "/api/v1/shops",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp_expired.status_code == 401

    resp_wrong_aud = client.get(
        "/api/v1/shops",
        headers={"Authorization": f"Bearer {make_supabase_jwt(uuid.uuid4(), audience='anon')}"},
    )
    assert resp_wrong_aud.status_code == 401


def test_shop_creation_and_cross_shop_isolation(client: TestClient) -> None:
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = {"Authorization": f"Bearer {make_supabase_jwt(user_a)}"}
    headers_b = {"Authorization": f"Bearer {make_supabase_jwt(user_b)}"}

    # User A creates Shop 1
    create_a = client.post(
        "/api/v1/shops",
        json={"name": "Anand Kirana", "shop_type": "kirana"},
        headers=headers_a,
    )
    assert create_a.status_code == 201
    shop_a = create_a.json()
    assert shop_a["name"] == "Anand Kirana"
    assert shop_a["role"] == "owner"
    assert shop_a["currency"] == "INR"

    # User B creates Shop 2
    create_b = client.post(
        "/api/v1/shops",
        json={"name": "Meena Stationery", "shop_type": "stationery"},
        headers=headers_b,
    )
    assert create_b.status_code == 201
    shop_b = create_b.json()

    # Each user only sees their own shops
    list_a = client.get("/api/v1/shops", headers=headers_a).json()
    assert [s["id"] for s in list_a] == [shop_a["id"]]

    list_b = client.get("/api/v1/shops", headers=headers_b).json()
    assert [s["id"] for s in list_b] == [shop_b["id"]]

    # Cross-shop reads and writes are denied with 403
    assert client.get(f"/api/v1/shops/{shop_a['id']}", headers=headers_b).status_code == 403
    assert (
        client.patch(
            f"/api/v1/shops/{shop_a['id']}",
            json={"name": "Hijacked Name"},
            headers=headers_b,
        ).status_code
        == 403
    )
    # Non-existent shop UUID also returns 403 to prevent tenant enumeration
    assert client.get(f"/api/v1/shops/{uuid.uuid4()}", headers=headers_b).status_code == 403


def test_shop_role_permissions_and_last_owner_protection(client: TestClient) -> None:
    owner_id = uuid.uuid4()
    staff_id = uuid.uuid4()
    owner_headers = {"Authorization": f"Bearer {make_supabase_jwt(owner_id)}"}
    staff_headers = {"Authorization": f"Bearer {make_supabase_jwt(staff_id)}"}

    shop = client.post(
        "/api/v1/shops",
        json={"name": "Cauvery Grocery", "shop_type": "grocery"},
        headers=owner_headers,
    ).json()
    shop_id = shop["id"]

    # Owner adds staff member
    add_staff = client.post(
        f"/api/v1/shops/{shop_id}/members",
        json={"user_id": str(staff_id), "role": "staff"},
        headers=owner_headers,
    )
    assert add_staff.status_code == 201
    assert add_staff.json()["role"] == "staff"

    # Staff can read shop profile, but cannot update shop or manage members
    read_as_staff = client.get(f"/api/v1/shops/{shop_id}", headers=staff_headers)
    assert read_as_staff.status_code == 200
    assert read_as_staff.json()["role"] == "staff"

    assert (
        client.patch(
            f"/api/v1/shops/{shop_id}",
            json={"name": "Staff Rename"},
            headers=staff_headers,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/shops/{shop_id}/members", headers=staff_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/members",
            json={"user_id": str(uuid.uuid4()), "role": "manager"},
            headers=staff_headers,
        ).status_code
        == 403
    )

    # Owner cannot demote themselves if they are the last active owner
    demote_last = client.post(
        f"/api/v1/shops/{shop_id}/members",
        json={"user_id": str(owner_id), "role": "manager"},
        headers=owner_headers,
    )
    assert demote_last.status_code == 409
