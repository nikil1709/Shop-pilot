"""Independently authored checks for marketing calculations and decisions."""

import json
import uuid
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.agents.marketing.agent import decide
from app.agents.marketing.calculations import campaign_metrics, evaluate_promotion
from app.agents.marketing.forecasting import forecast
from app.agents.marketing.schemas import (
    Campaign,
    DecisionPacket,
    DecisionRequest,
    ForecastRequest,
    Offer,
    Product,
    Promotion,
)
from app.agents.marketing.tools import AnalyzeQuestion, route_question
from tests.conftest import make_supabase_jwt


@pytest.fixture()
def example():
    return {
        "request_id": "independent-17",
        "finance_management_agent": {
            "marketing_budget_paise": 5000,
            "minimum_contribution_margin_percent": 20,
        },
        "inventory_management_agent": {
            "products": [
                {
                    "product_id": "ceramic-mug",
                    "available_stock": 74,
                    "reserved_stock": 4,
                    "safety_stock": 5,
                    "selling_price_paise": 10000,
                    "variable_cost_paise": 6000,
                }
            ]
        },
        "customer_behaviour_agent": {
            "forecast_horizon_days": 7,
            "forecast_confidence": "medium",
            "estimated_baseline_demand": [
                {"product_id": "ceramic-mug", "quantity": 30, "upper_quantity": 35},
            ],
        },
        "candidates": [
            {
                "campaign_id": "mug-test",
                "channel": "Instagram",
                "product_id": "ceramic-mug",
                "spend_paise": 5000,
                "conservative_incremental_orders": 10,
                "expected_incremental_orders": 15,
                "optimistic_incremental_orders": 20,
                "baseline_orders_receiving_offer": 10,
                "offer": {"discount_percent": 10},
            }
        ],
    }


def run_example(example):
    return decide(DecisionRequest.model_validate(example))


def test_independent_campaign_arithmetic():
    result = campaign_metrics(
        Campaign(
            name="Market stall",
            spend_paise=20000,
            attributed_revenue_paise=90000,
            incremental_revenue_paise=40000,
            incremental_variable_cost_paise=26000,
            clicks=40,
            impressions=1000,
            conversions=8,
            new_customers=5,
            cohort_customers=12,
            returning_customers=3,
            contribution_per_sale_paise=3500,
        )
    )
    assert result.net_contribution_paise == -6000
    assert result.roi_percent == -30
    assert result.roas == 4.5
    assert result.cac_paise == 4000
    assert result.cpa_paise == 2500
    assert result.ctr_percent == 4
    assert result.conversion_percent == 20
    assert result.retention_percent == 25
    assert result.break_even_sales == 6
    assert result.findings


def test_zero_denominators_and_missing_revenue():
    result = campaign_metrics(Campaign(name="Organic", spend_paise=0, impressions=0, clicks=0))
    for field in ("roi_percent", "roas", "ctr_percent", "net_contribution_paise"):
        assert getattr(result, field) is None


@pytest.mark.parametrize(
    "patch",
    [
        {"spend_paise": -1},
        {"spend_paise": 1.1},
        {"impressions": 10, "clicks": 11},
        {"cohort_customers": 2, "returning_customers": 3},
    ],
)
def test_invalid_history(patch):
    with pytest.raises(ValidationError):
        Campaign.model_validate({"name": "Ad", "spend_paise": 0, **patch})


def test_bogo_below_finance_margin():
    result = evaluate_promotion(
        Promotion(
            product=Product(
                product_id="pens",
                selling_price_paise=3000,
                variable_cost_paise=1400,
                available_stock=20,
            ),
            offer=Offer(free_units=1),
            campaign_spend_paise=1000,
            baseline_orders=4,
            expected_orders=11,
            minimum_contribution_margin_percent=10,
        )
    )
    assert result.contribution_per_order_paise == 200
    assert result.baseline_contribution_paise == 6400
    assert result.break_even_orders == 37
    assert result.expected_profit_difference_paise == -5200
    assert result.maximum_discount_percent is None
    assert not result.stock_compliance
    assert not result.margin_compliance


def test_discount_limit_and_rounding():
    result = evaluate_promotion(
        Promotion(
            product=Product(
                product_id="soap",
                selling_price_paise=10001,
                variable_cost_paise=6000,
                available_stock=20,
            ),
            offer=Offer(discount_percent=50),
            campaign_spend_paise=0,
            baseline_orders=1,
            minimum_contribution_margin_percent=20,
        )
    )
    assert result.offer_price_paise == 5001
    assert result.maximum_discount_percent == pytest.approx(100 * (1 - 7500 / 10001))
    assert result.break_even_orders is None


def test_cannibalisation_and_versioned_packet(example):
    packet = run_example(example)
    assert packet.status == "recommended"
    assert packet.estimated_marketing_cost_inr == 50
    assert packet.estimated_net_contribution_inr == 300
    assert packet.estimated_incremental_revenue_inr == 1250
    assert packet.recommended_campaigns[0].conservative_contribution_paise == 15000
    assert packet.estimated_additional_sales[0].quantity == 15
    assert packet.inventory_compliance and packet.budget_compliance and packet.margin_compliance
    assert DecisionPacket.model_validate_json(packet.model_dump_json()) == packet
    assert packet.recipient == "final_decision_maker_agent"
    assert packet.requires_human_approval and packet.approval_status == "pending"


@pytest.mark.parametrize(
    ("section", "field", "value", "message"),
    [
        ("finance_management_agent", "marketing_budget_paise", 0, "budget"),
        ("finance_management_agent", "minimum_contribution_margin_percent", 40, "margin"),
        ("product", "available_stock", 49, "stock"),
        ("product", "safe_to_sell", False, "unsafe"),
        ("product", "expiry_date", date.today().isoformat(), "expires"),
        ("candidate", "channel", "WhatsApp Business", "consent"),
        ("candidate", "conservative_incremental_orders", 1, "costs"),
    ],
)
def test_conflicting_constraints(example, section, field, value, message):
    target = (
        example["inventory_management_agent"]["products"][0]
        if section == "product"
        else example["candidates"][0]
        if section == "candidate"
        else example[section]
    )
    target[field] = value
    packet = run_example(example)
    assert packet.status == "no_feasible_campaign"
    assert not packet.recommended_campaigns
    assert any(message in risk for risk in packet.comparisons[0].risks)


def test_shared_stock_and_budget(example):
    example["finance_management_agent"]["marketing_budget_paise"] = 10000
    example["candidates"].append({**example["candidates"][0], "campaign_id": "mug-second"})
    assert len(run_example(example).recommended_campaigns) == 1
    example["inventory_management_agent"]["products"][0]["available_stock"] = 100
    assert len(run_example(example).recommended_campaigns) == 2


def test_missing_data_and_missing_cannibalisation(example):
    assert decide(DecisionRequest(request_id="empty")).estimated_marketing_cost_inr is None
    example["candidates"][0].pop("baseline_orders_receiving_offer")
    result = run_example(example)
    assert result.status == "requires_additional_information"
    assert "full-price purchases" in result.missing_information[0]
    assert result.estimated_net_contribution_inr is None


def test_inventory_expiry_before_campaign_end(example):
    example["inventory_management_agent"]["products"][0]["expiry_date"] = (
        date.today() + timedelta(days=5)
    ).isoformat()
    assert run_example(example).status == "no_feasible_campaign"


def test_forecast_validation_and_uncertainty():
    result = forecast(ForecastRequest(series=[7, 10, 13, 16, 19, 22, 25, 28], periods=2))
    assert result.method == "linear_regression"
    assert result.expected == [31, 34]
    assert result.validation_mae == 0
    noisy = forecast(ForecastRequest(series=[3, 10, 8, 9, 12, 4, 9, 2, 10], periods=2))
    assert noisy.conservative[0] < noisy.expected[0] < noisy.optimistic[0]
    assert forecast(ForecastRequest(series=[5, 10])).provenance == "insufficient_data"
    with pytest.raises(ValidationError):
        ForecastRequest(series=[float("nan")])
    assert forecast(ForecastRequest(series=[-3] * 8, metric="contribution_paise")).expected == [-3]


def test_tool_routing_and_absent_evidence():
    routed = route_question(
        AnalyzeQuestion(
            question="Forecast next week's orders",
            forecast=ForecastRequest(series=[5] * 6),
        )
    )
    assert routed.tool == "forecast"
    assert routed.result.expected == [5]
    assert route_question(AnalyzeQuestion(question="Show my ROAS")).missing_information
    assert route_question(AnalyzeQuestion(question="Hello")).tool is None


def test_retrieval_and_model_narration_preserve_amounts(example, monkeypatch, tmp_path):
    index = tmp_path / "train.jsonl"
    index.write_text(json.dumps({"metadata": {"category": "budget_allocation"}}), encoding="utf-8")
    monkeypatch.setenv("MARKETING_RETRIEVAL_TRAIN_JSONL", str(index))
    monkeypatch.delenv("MARKETING_MODEL_URL", raising=False)
    offline = run_example(example)
    assert offline.explanation_mode == "retrieval"
    assert offline.reference_topics == ["budget_allocation"]

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            return b'{"choices":[{"message":{"content":"Review this Instagram proposal."}}]}'

    def fake_model(request, timeout):
        assert b"ceramic-mug" not in request.data
        assert b"5000" not in request.data
        return Response()

    monkeypatch.setattr("app.agents.marketing.knowledge.urlopen", fake_model)
    monkeypatch.setenv("MARKETING_MODEL_URL", "http://localhost/model")
    monkeypatch.setenv("MARKETING_MODEL_NAME", "example")
    monkeypatch.setenv("MARKETING_MODEL_LOCAL", "1")
    local = run_example(example)
    assert local.explanation_mode == "local_model"
    assert local.estimated_net_contribution_inr == offline.estimated_net_contribution_inr


def test_api_tenant_auth_history_upsert_and_packet(client, example):
    def user():
        return {"Authorization": f"Bearer {make_supabase_jwt(uuid.uuid4())}"}

    owner = user()
    other = user()
    shop = client.post(
        "/api/v1/shops",
        headers=owner,
        json={
            "name": "Example Mug Shop",
            "shop_type": "other",
        },
    ).json()
    base = f"/api/marketing/shops/{shop['id']}"
    assert client.get("/api/marketing/health").status_code == 200
    query = client.get("/api/marketing/metrics", params={"shop_id": shop["id"]}, headers=owner)
    assert query.status_code == 200
    assert client.get(base + "/metrics").status_code == 401
    assert client.get(base + "/metrics", headers=other).status_code == 403
    assert client.get(base + "/campaigns", headers=owner).json() == {"campaigns": []}

    campaign = {"name": "Saturday", "spend_paise": 500, "attributed_revenue_paise": 2500}
    endpoint = base + f"/campaigns/{uuid.uuid4()}"
    for _ in range(2):
        result = client.put(endpoint, headers=owner, json=campaign)
        assert result.status_code == 200
        assert result.json()["roas"] == 5
    summary = client.get(base + "/metrics", headers=owner).json()
    assert summary["campaign_count"] == 1
    assert summary["spend_paise"] == 500
    assert summary["net_contribution_paise"] is None
    outcome = client.post(base + "/agent-decision", headers=owner, json=example)
    assert outcome.status_code == 200
    assert outcome.json()["estimated_net_contribution_inr"] == 300
    bad = client.post(base + "/recommend", headers=owner, json={**example, "business_id": "other"})
    assert bad.status_code == 422
    bad = client.post(base + "/forecast", headers=owner, json={"series": [-1]})
    assert bad.status_code == 422


def test_comparable_baseline_can_show_negative_incremental_revenue():
    outcome = campaign_metrics(
        Campaign(
            name="Holdout test",
            spend_paise=100,
            observed_campaign_revenue_paise=4500,
            comparable_baseline_revenue_paise=5000,
            incremental_variable_cost_paise=0,
        )
    )
    assert outcome.incremental_revenue_paise == -500
    assert outcome.net_contribution_paise == -600


def test_campaign_can_forecast_orders_from_history(example):
    candidate = example["candidates"][0]
    for field in ("conservative", "expected", "optimistic"):
        candidate.pop(f"{field}_incremental_orders")
    candidate["historical_incremental_orders"] = [8, 9, 10, 11, 12, 13, 14]
    candidate["historical_period_days"] = 7
    outcome = run_example(example)
    assert outcome.status == "recommended"
    assert outcome.provenance == "statistical_forecast"
    assert outcome.recommended_campaigns[0].forecast_method == "linear_regression"
    assert outcome.estimated_net_contribution_inr == 300
    candidate["historical_period_days"] = 14
    assert run_example(example).status == "requires_additional_information"


def test_optimizer_considers_whole_allocations(example):
    example["finance_management_agent"]["marketing_budget_paise"] = 10000
    example["inventory_management_agent"]["products"][0]["available_stock"] = 150
    base = {
        **example["candidates"][0],
        "offer": {},
        "baseline_orders_receiving_offer": 0,
    }
    example["candidates"] = [
        {**base, "campaign_id": "a-large", "spend_paise": 8000},
        {**base, "campaign_id": "b-small"},
        {**base, "campaign_id": "c-small"},
    ]
    example["candidates"][0]["conservative_incremental_orders"] = 13
    result = run_example(example)
    assert {item.campaign_id for item in result.recommended_campaigns} == {"b-small", "c-small"}
    assert result.estimated_marketing_cost_inr == 100


def test_inr_handoff_with_no_campaign_is_a_structured_missing_data_response():
    request = DecisionRequest.model_validate(
        {
            "request_id": "MKT-001",
            "business_id": "BUS-001",
            "business_type": "Grocery store",
            "location": "Chennai",
            "finance_management_agent": {
                "marketing_budget_inr": 15000,
                "minimum_contribution_margin_percent": 15,
            },
            "inventory_management_agent": {
                "products": [
                    {
                        "product_id": "P001",
                        "product_name": "Rice",
                        "available_stock": 300,
                        "unit": "kg",
                        "selling_price_inr": 65,
                        "variable_cost_inr": 45,
                    }
                ]
            },
            "customer_behaviour_agent": {
                "forecast_horizon_days": 30,
                "forecast_confidence": "medium",
                "estimated_baseline_demand": [
                    {"product_id": "P001", "quantity": 180, "unit": "kg"}
                ],
            },
        }
    )
    assert request.finance_management_agent.marketing_budget_paise == 1500000
    assert request.inventory_management_agent.products[0].selling_price_paise == 6500
    packet = decide(request)
    assert packet.status == "requires_additional_information"
    assert packet.estimated_net_contribution_inr is None
    assert packet.budget_compliance is None
    assert packet.approval_status == "pending"
