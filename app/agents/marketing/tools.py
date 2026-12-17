"""Route owner questions to typed analytics without letting prose become calculation input."""

import re
from typing import Literal

from pydantic import Field

from .agent import decide
from .calculations import campaign_metrics, evaluate_promotion
from .forecasting import forecast
from .schemas import (
    Analyze,
    CampaignResult,
    DecisionPacket,
    DecisionRequest,
    ForecastRequest,
    ForecastResponse,
    Promotion,
    PromotionResult,
    Schema,
)

Tool = Literal["analyze", "forecast", "evaluate_discount", "optimize_budget", "compare_strategies"]


class AnalyzeQuestion(Schema):
    question: str = Field(min_length=1, max_length=500)
    historical: Analyze | None = None
    forecast: ForecastRequest | None = None
    promotion: Promotion | None = None
    decision: DecisionRequest | None = None


class ToolResult(Schema):
    tool: Tool | None = None
    result: list[CampaignResult] | DecisionPacket | PromotionResult | ForecastResponse | None = None
    missing_information: list[str] = Field(default_factory=list)


def route_question(payload: AnalyzeQuestion) -> ToolResult:
    words = set(re.findall(r"[a-z]+", payload.question.lower()))
    if words & {"compare", "versus", "vs"}:
        tool = "compare_strategies"
    elif words & {"forecast", "predict", "projection"}:
        tool = "forecast"
    elif words & {"discount", "bogo", "bundle", "reward", "coupon"}:
        tool = "evaluate_discount"
    elif words & {"budget", "recommend", "allocate", "reallocate"}:
        tool = "optimize_budget"
    elif words & {
        "roi",
        "roas",
        "cac",
        "cpa",
        "ctr",
        "retention",
        "performance",
        "profitability",
    }:
        tool = "analyze"
    else:
        return ToolResult(
            missing_information=[
                "Specify performance, forecasting, discounts, budget or comparison."
            ]
        )

    if tool == "forecast" and payload.forecast is not None:
        return ToolResult(tool=tool, result=forecast(payload.forecast))
    if tool == "evaluate_discount" and payload.promotion is not None:
        return ToolResult(tool=tool, result=evaluate_promotion(payload.promotion))
    if tool == "analyze" and payload.historical is not None:
        return ToolResult(
            tool=tool, result=[campaign_metrics(item) for item in payload.historical.campaigns]
        )
    if tool in {"optimize_budget", "compare_strategies"} and payload.decision is not None:
        return ToolResult(
            tool=tool,
            result=decide(
                payload.decision,
                compare_only=tool == "compare_strategies",
            ),
        )
    fields = {
        "forecast": "forecast",
        "evaluate_discount": "promotion",
        "analyze": "historical",
        "optimize_budget": "decision",
        "compare_strategies": "decision",
    }
    return ToolResult(tool=tool, missing_information=[f"Supply the {fields[tool]} input."])
