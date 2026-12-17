"""Tests for health endpoints and application configuration."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_root_health_returns_ok() -> None:
    settings = Settings(
        environment="test",
        database_url=None,
        adaption_api_key=None,
    )
    client = TestClient(create_app(settings))

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "shoppilot-backend"
    assert payload["environment"] == "test"
    assert payload["checks"] == {
        "api": "up",
        "database": "not_configured",
        "adaption_ai": "not_configured",
    }
    assert "timestamp" in payload


def test_v1_health_reflects_configured_dependencies_without_leaking_secrets() -> None:
    secret_key = "adaption-secret-do-not-leak"
    db_url = "postgresql+psycopg://user:supersecret@localhost:5432/shoppilot"
    settings = Settings(
        environment="production",
        database_url=db_url,
        adaption_api_key=secret_key,
    )
    client = TestClient(create_app(settings))

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body_text = response.text
    assert secret_key not in body_text
    assert "supersecret" not in body_text

    payload = response.json()
    assert payload["checks"] == {
        "api": "up",
        "database": "configured",
        "adaption_ai": "configured",
    }


def test_cors_origins_parses_comma_separated_string() -> None:
    settings = Settings(cors_origins="https://app.shoppilot.in, http://localhost:3000")
    assert settings.cors_origins == ["https://app.shoppilot.in", "http://localhost:3000"]
