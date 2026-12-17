import json
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from adaption import Adaption
from pydantic import ValidationError

from app.core.config import Settings
from app.services.adaption_service import AdaptionService


def service(calls, fail="", **kwargs):
    def respond(request):
        body = json.loads(request.content)
        calls[body["model"]] = body
        if body["model"] == fail:
            raise httpx.ReadTimeout("private diagnostic")
        content = {"type": "output_text", "text": body["model"] + " result"}
        return httpx.Response(
            200,
            json={
                "object": "response",
                "status": "completed",
                "output": [{"type": "message", "role": "assistant", "content": [content]}],
            },
        )

    client = Adaption(
        api_key="test-only",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    )
    settings = Settings(
        _env_file=None,
        adaption_model="final",
        finance_model="finance",
        customer_model="customer",
        specialist_chat_url=kwargs.pop("url", ""),
        **kwargs,
    )
    return AdaptionService(settings, client=client)


def ask(provider):
    return provider.generate_copilot_answer(
        question="Offer a discount?",
        language="ta",
        verified_context={"budget": 500},
    )


def test_copilot():
    calls = {}
    assert ask(service(calls)) == "final result"
    assert calls["finance"]["input"] == calls["customer"]["input"]
    payload = json.loads(calls["final"]["input"])
    assert payload["context"] == json.loads(calls["finance"]["input"])
    assert payload["advisory_opinions"] == {
        "customer": "customer result",
        "finance": "finance result",
    }
    assert "Tamil" in calls["final"]["instructions"]


def test_partial_failure(caplog):
    calls = {}
    assert ask(service(calls, fail="finance")) == "final result"
    assert json.loads(calls["final"]["input"])["advisory_opinions"] == {
        "customer": "customer result",
    }
    assert "private diagnostic" not in caplog.text


def test_final_failure():
    assert ask(service({}, fail="final")) is None


@pytest.mark.parametrize("trained", [False, True])
def test_plan(monkeypatch, trained):
    def post(url, **kwargs):
        role = kwargs["json"]["model"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": role}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    calls = {}
    snapshot = SimpleNamespace(
        shop_name="Shop",
        currency="INR",
        as_of_date=date.today(),
        finance=SimpleNamespace(spendable_procurement_budget=500, minimum_cash_reserve=50),
    )
    plan = SimpleNamespace(model_dump=lambda mode: {"total_spend": 200})
    findings = [SimpleNamespace(agent_name="marketing", status="ok", summary="slow sales")]
    assert (
        service(calls, local_qwen_reviews=trained).narrate_action_plan(
            snapshot=snapshot,
            optimization=plan,
            findings=findings,
        )
        == "final result"
    )
    data = json.loads(calls["final"]["input"])
    assert data["context"]["agent_summaries"][0]["summary"] == "slow sales"
    expected = {"customer", "finance", "inventory"} if trained else {"customer", "finance"}
    assert set(data["advisory_opinions"]) == expected


def test_separate_credentials(monkeypatch):
    calls = {}
    headers = []

    def post(url, **kwargs):
        headers.append(kwargs["headers"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "review"}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    assert (
        ask(
            service(
                calls, url="https://example.org/v1/chat/completions", specialist_api_key="separate"
            )
        )
        == "final result"
    )
    assert headers == [{"Authorization": "Bearer separate"}] * 2
    assert list(calls) == ["final"]


def test_offline():
    settings = Settings(_env_file=None, adaption_api_key=None)
    assert ask(AdaptionService(settings)) is None


def test_insecure_remote_url():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, specialist_chat_url="http://example.org/chat")


def test_local_review_routing(monkeypatch):
    calls = {}
    roles = []

    def post(url, **kwargs):
        assert url == "http://specialists:8080/v1/chat/completions"
        assert not kwargs["headers"]
        role = kwargs["json"]["model"]
        roles.append(role)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": role}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    provider = service(calls, local_qwen_reviews=True, specialist_api_key="private")
    assert ask(provider) == "final result"
    assert sorted(roles) == ["customer", "finance", "inventory"]
    assert json.loads(calls["final"]["input"])["advisory_opinions"] == {
        "customer": "customer",
        "finance": "finance",
        "inventory": "inventory",
    }


def test_trained_summary_delivery(monkeypatch, caplog):
    calls = {}

    def post(url, **kwargs):
        assert not kwargs["headers"]
        role = kwargs["json"]["model"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "private " + role}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    provider = service(calls, local_qwen_reviews=True)
    provider.model = "stack/shoppilot-qwen-summary"
    with caplog.at_level("INFO", logger="app.services.adaption_service"):
        assert ask(provider) == provider.model + " result"
    data = json.loads(calls[provider.model]["input"])
    assert data["advisory_opinions"] == {
        "customer": "private customer",
        "finance": "private finance",
        "inventory": "private inventory",
    }
    assert "Reviews included for summary: customer, finance, inventory" in caplog.text
    assert "private customer" not in caplog.text
    assert "private finance" not in caplog.text
    assert "private inventory" not in caplog.text


@pytest.mark.parametrize(
    "status, message",
    [
        ("incomplete", "partial answer"),
        ("completed", "<think>private</think>"),
        ("completed", "private</think>"),
    ],
)
def test_unusable_summary_falls_back(status, message):
    response = SimpleNamespace(status=status, output_text=message)
    client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
    assert ask(AdaptionService(Settings(_env_file=None), client=client)) is None


def test_inventory_timeout_keeps_other_reviews(monkeypatch):
    calls = {}

    def post(url, **kwargs):
        role = kwargs["json"]["model"]
        if role == "inventory":
            raise httpx.ReadTimeout("inventory timeout")
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": role}}]},
        )

    monkeypatch.setattr(httpx, "post", post)
    assert ask(service(calls, local_qwen_reviews=True)) == "final result"
    reviews = json.loads(calls["final"]["input"])["advisory_opinions"]
    assert reviews == {"customer": "customer", "finance": "finance"}
