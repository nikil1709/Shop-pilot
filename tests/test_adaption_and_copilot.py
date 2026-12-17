"""Tests for AdaptionService SDK wrapper, error fallback, and bilingual Copilot."""

import uuid
from types import SimpleNamespace

import httpx
from adaption import APIConnectionError
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.agents import CopilotAskRequest
from app.services.adaption_service import AdaptionService, get_explanation_provider
from app.services.copilot_service import CopilotService, detect_language
from tests.conftest import make_supabase_jwt
from tests.test_langgraph_analyses import _seed_kirana_via_api


class _FakeResponsesAPI:
    def __init__(self, *, text: str | None = None, exc: Exception | None = None) -> None:
        self._text = text
        self._exc = exc
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs):  # type: ignore[no-untyped-def]
        self.calls.append(kwargs)
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(output_text=self._text, output=[])


class _FakeAdaptionClient:
    def __init__(self, *, text: str | None = None, exc: Exception | None = None) -> None:
        self.responses = _FakeResponsesAPI(text=text, exc=exc)


def test_adaption_service_success_and_error_fallback(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id = uuid.uuid4()
    headers = {"Authorization": f"Bearer {make_supabase_jwt(user_id)}"}
    shop_id_str, _ = _seed_kirana_via_api(client, headers)
    shop_id = uuid.UUID(shop_id_str)

    # Unconfigured settings yield DeterministicExplanationProvider
    unconfigured = Settings(environment="test", adaption_api_key=None)
    assert not isinstance(get_explanation_provider(unconfigured), AdaptionService)

    # Configured mocked Adaption client succeeds
    fake_client = _FakeAdaptionClient(text="Restock Milk and Rice within INR 4500.00.")
    service_ok = AdaptionService(
        Settings(environment="test", adaption_api_key="test-key", adaption_model="qwen3.5-397b"),
        client=fake_client,
    )
    resp_ok = CopilotService.ask(
        db_session,
        shop_id=shop_id,
        payload=CopilotAskRequest(question="What should I prioritize this week?", language="en"),
        settings=unconfigured,
        adaption_service=service_ok,
    )
    assert resp_ok.provider == "adaption"
    assert resp_ok.read_only is True
    assert "4500.00" in resp_ok.answer
    assert len(fake_client.responses.calls) == 1
    assert fake_client.responses.calls[0]["model"] == "qwen3.5-397b"

    # Provider connection error falls back cleanly to deterministic response
    dummy_req = httpx.Request("POST", "https://api.adaptionlabs.ai/v1/responses")
    failing_client = _FakeAdaptionClient(exc=APIConnectionError(request=dummy_req))
    service_fail = AdaptionService(
        Settings(environment="test", adaption_api_key="test-key"),
        client=failing_client,
    )
    resp_fallback = CopilotService.ask(
        db_session,
        shop_id=shop_id,
        payload=CopilotAskRequest(question="How much can I spend today?", language="en"),
        settings=unconfigured,
        adaption_service=service_fail,
    )
    assert resp_fallback.provider == "deterministic"
    assert "4500.00" in resp_fallback.answer
    assert "500.00" in resp_fallback.answer


def test_copilot_api_english_tamil_and_shop_isolation(client: TestClient) -> None:
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = {"Authorization": f"Bearer {make_supabase_jwt(user_a)}"}
    headers_b = {"Authorization": f"Bearer {make_supabase_jwt(user_b)}"}

    shop_id, _ = _seed_kirana_via_api(client, headers_a)

    # Language detection check
    assert detect_language("இந்த வாரம் என்ன பொருட்கள் வாங்க வேண்டும்?", "auto") == "ta"
    assert detect_language("Which items need restocking?", "auto") == "en"

    # Expiry question
    exp_resp = client.post(
        f"/api/v1/shops/{shop_id}/copilot/ask",
        json={"question": "Which products are approaching expiry?", "language": "en"},
        headers=headers_a,
    )
    assert exp_resp.status_code == 200
    exp_body = exp_resp.json()
    assert exp_body["read_only"] is True
    assert exp_body["language"] == "en"
    assert "Milk" in exp_body["answer"]
    assert len(exp_body["facts_used"]) >= 4

    # Budget reduction question (non-mutating sensitivity)
    red_resp = client.post(
        f"/api/v1/shops/{shop_id}/copilot/ask",
        json={"question": "What changes if I reduce my budget?", "language": "en"},
        headers=headers_a,
    )
    assert red_resp.status_code == 200
    assert "3600.00" in red_resp.json()["answer"]

    # Tamil question with language="auto"
    ta_resp = client.post(
        f"/api/v1/shops/{shop_id}/copilot/ask",
        json={"question": "இந்த வாரம் என்ன பொருட்கள் வாங்க வேண்டும்?", "language": "auto"},
        headers=headers_a,
    )
    assert ta_resp.status_code == 200
    ta_body = ta_resp.json()
    assert ta_body["language"] == "ta"
    assert "4500.00" in ta_body["answer"]

    # Cross-shop isolation
    assert (
        client.post(
            f"/api/v1/shops/{shop_id}/copilot/ask",
            json={"question": "How much can I spend today?"},
            headers=headers_b,
        ).status_code
        == 403
    )
