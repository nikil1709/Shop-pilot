from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[int, Field(ge=0, le=10**10, strict=True)]
Units = Annotated[int, Field(ge=0, le=10**7, strict=True)]
Percent = Annotated[float, Field(ge=0, le=100)]
Identifier = Annotated[str, Field(min_length=1, max_length=100)]
Channel = Literal[
    "Google Ads",
    "Instagram",
    "Facebook",
    "WhatsApp Business",
    "Local advertising",
    "Flyers",
    "Referral",
    "Loyalty",
    "Organic",
]


def convert_inr(values, *fields):
    if not isinstance(values, dict):
        return values
    data = values.copy()
    for field in fields:
        key = field + "_inr"
        target = field + "_paise"
        if key not in data:
            continue
        if target in data:
            raise ValueError(f"Supply only one currency representation for {field}")
        try:
            amount = Decimal(str(data.pop(key)))
        except InvalidOperation as exc:
            raise ValueError(f"{key} must be a valid INR amount") from exc
        if (
            not amount.is_finite()
            or not 0 <= amount <= 10**8
            or amount.quantize(Decimal("0.01")) != amount
        ):
            raise ValueError(f"{key} must be nonnegative and precise to the nearest paise")
        data[target] = int(amount * 100)
    return data


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Campaign(Schema):
    provenance: Literal["historical_observation", "fictional_demo"] = "historical_observation"
    name: Identifier
    spend_paise: Money
    attributed_revenue_paise: Money | None = None
    incremental_revenue_paise: (
        Annotated[int, Field(ge=-(10**10), le=10**10, strict=True)] | None
    ) = None
    observed_campaign_revenue_paise: Money | None = None
    comparable_baseline_revenue_paise: Money | None = None
    incremental_variable_cost_paise: Money | None = None
    impressions: Units | None = None
    clicks: Units | None = None
    conversions: Units | None = None
    new_customers: Units | None = None
    cohort_customers: Units | None = None
    returning_customers: Units | None = None
    contribution_per_sale_paise: Money | None = None

    @model_validator(mode="after")
    def counts(self):
        for part, total in [
            (self.clicks, self.impressions),
            (self.conversions, self.clicks),
            (self.new_customers, self.conversions),
            (self.returning_customers, self.cohort_customers),
        ]:
            if part is not None and total is not None and part > total:
                raise ValueError("Subset counts must be at most their corresponding totals")
        if (
            self.observed_campaign_revenue_paise is not None
            and self.comparable_baseline_revenue_paise is not None
            and self.incremental_revenue_paise is not None
        ):
            difference = (
                self.observed_campaign_revenue_paise - self.comparable_baseline_revenue_paise
            )
            if self.incremental_revenue_paise != difference:
                raise ValueError(
                    "Incremental revenue differs from the observed and baseline figures"
                )
        return self


class Analyze(Schema):
    campaigns: list[Campaign] = Field(max_length=200)


class Finance(Schema):
    marketing_budget_paise: Money
    minimum_contribution_margin_percent: Percent

    @model_validator(mode="before")
    @classmethod
    def accept_inr(cls, values):
        return convert_inr(values, "marketing_budget")


class Product(Schema):
    product_id: Identifier
    available_stock: Units
    reserved_stock: Units = 0
    safety_stock: Units = 0
    selling_price_paise: Money = Field(gt=0)
    variable_cost_paise: Money
    expiry_date: date | None = None
    replenishment_date: date | None = None
    safe_to_sell: bool = True
    stock_condition: Literal["normal", "slow_moving", "dead_stock", "overstock"] = "normal"
    holding_cost_per_unit_paise: Money | None = None

    product_name: Identifier | None = None
    unit: Identifier | None = None

    @model_validator(mode="before")
    @classmethod
    def accept_inr(cls, values):
        return convert_inr(values, "selling_price", "variable_cost")

    @model_validator(mode="after")
    def reserve(self):
        if self.reserved_stock > self.available_stock:
            raise ValueError("Reserved stock exceeds available stock")
        return self


class Inventory(Schema):
    products: list[Product] = Field(max_length=100)


class Demand(Schema):
    product_id: Identifier
    quantity: Units
    upper_quantity: Units | None = None
    unit: Identifier | None = None

    @model_validator(mode="after")
    def range_is_ordered(self):
        if self.upper_quantity is not None and self.upper_quantity < self.quantity:
            raise ValueError("Upper demand must cover baseline demand")
        return self


class Customer(Schema):
    forecast_horizon_days: int = Field(ge=1, le=365)
    estimated_baseline_demand: list[Demand] = Field(max_length=100)
    forecast_confidence: Literal["low", "medium", "high"]
    preferred_channels: list[Channel] = Field(default_factory=list, max_length=9)
    repeat_purchase_percent: Percent | None = None
    seasonal_evidence: str | None = Field(default=None, max_length=400)


class Offer(Schema):
    paid_units: int = Field(default=1, ge=1, le=100)
    free_units: int = Field(default=0, ge=0, le=100)
    discount_percent: Percent = 0
    reward_cost_paise: Money = 0


class Candidate(Schema):
    campaign_id: Identifier
    channel: Channel
    product_id: Identifier
    spend_paise: Money
    conservative_incremental_orders: Units | None = None
    expected_incremental_orders: Units | None = None
    optimistic_incremental_orders: Units | None = None
    historical_incremental_orders: list[Units] = Field(default_factory=list, max_length=2000)
    historical_period_days: int | None = Field(default=None, ge=1, le=365)
    baseline_orders_receiving_offer: Units = 0
    expected_new_customers: Units | None = None
    consent_confirmed: bool = False
    offer: Offer = Field(default_factory=Offer)

    @model_validator(mode="after")
    def ordered(self):
        low, expected, high = (
            self.conservative_incremental_orders,
            self.expected_incremental_orders,
            self.optimistic_incremental_orders,
        )
        supplied = sum(value is not None for value in (low, expected, high))
        if supplied not in (0, 3) or (supplied and not low <= expected <= high):
            raise ValueError("Provide all three campaign scenarios in increasing order")
        if supplied and self.historical_incremental_orders:
            raise ValueError("Choose supplied scenarios or historical incremental orders")
        if expected is not None and self.expected_new_customers is not None:
            if self.expected_new_customers > expected:
                raise ValueError("New customers exceed expected incremental orders")
        return self


class DecisionRequest(Schema):
    schema_version: Literal["1.0"] = "1.0"
    request_id: Identifier
    business_id: Identifier | None = None
    business_type: Identifier | None = None
    location: Identifier | None = None
    season: Identifier | None = None
    as_of_date: date = Field(default_factory=date.today)
    finance_management_agent: Finance | None = None
    inventory_management_agent: Inventory | None = None
    customer_behaviour_agent: Customer | None = None
    candidates: list[Candidate] = Field(default_factory=list, max_length=18)

    @model_validator(mode="after")
    def unique_ids(self):
        groups = [
            [item.campaign_id for item in self.candidates],
            [item.product_id for item in self.inventory_management_agent.products]
            if self.inventory_management_agent
            else [],
            [item.product_id for item in self.customer_behaviour_agent.estimated_baseline_demand]
            if self.customer_behaviour_agent
            else [],
        ]
        if any(len(group) != len(set(group)) for group in groups):
            raise ValueError("Campaign, inventory and demand IDs must be unique within each list")
        return self


class Promotion(Schema):
    product: Product
    offer: Offer
    baseline_orders: Units
    campaign_spend_paise: Money
    minimum_contribution_margin_percent: Percent
    expected_orders: Units | None = None


class ForecastRequest(Schema):
    series: list[float] = Field(min_length=1, max_length=2000)
    periods: int = Field(default=1, ge=1, le=84)
    seasonal_period: int | None = Field(default=None, ge=2, le=52)
    metric: Literal[
        "orders", "new_customers", "revenue_paise", "contribution_paise", "budget_paise", "units"
    ] = "units"

    @model_validator(mode="after")
    def validate_series(self):
        from math import isfinite

        if any(
            not isfinite(value)
            or abs(value) > 10**12
            or (value < 0 and self.metric != "contribution_paise")
            for value in self.series
        ):
            raise ValueError("Historical observations must be finite and within metric bounds")
        return self


class ForecastResponse(Schema):
    provenance: str
    metric: str
    method: str | None = None
    historical_observations: int
    validation_mae: float | None = None
    expected: list[float] | None = None
    conservative: list[float] | None = None
    optimistic: list[float] | None = None
    explanation: str


class CampaignResult(Schema):
    provenance: Literal["historical_observation", "fictional_demo"]
    name: str
    spend_paise: int
    attributed_revenue_paise: int | None
    incremental_revenue_paise: int | None
    net_contribution_paise: int | None
    roi_percent: float | None
    roas: float | None
    cac_paise: float | None
    cpa_paise: float | None
    ctr_percent: float | None
    conversion_percent: float | None
    retention_percent: float | None
    break_even_sales: int | None
    findings: list[str]


class PromotionResult(Schema):
    provenance: Literal["simulation"] = "simulation"
    offer_price_paise: int
    contribution_per_order_paise: int
    margin_percent: float | None
    regular_margin_percent: float
    maximum_discount_percent: float | None
    baseline_contribution_paise: int
    break_even_orders: int | None
    expected_profit_difference_paise: int | None
    margin_compliance: bool
    stock_compliance: bool | None


class Comparison(Schema):
    campaign_id: str
    channel: Channel
    product_id: str
    spend_paise: int
    incremental_revenue_paise: int | None = None
    conservative_contribution_paise: int | None = None
    expected_contribution_paise: int | None = None
    optimistic_contribution_paise: int | None = None
    additional_units: int | None = None
    stock_claim_units: int | None = None
    expected_new_customers: int | None = None
    demand_provenance: Literal["simulation", "statistical_forecast"] | None = None
    forecast_method: str | None = None
    eligible: bool = False
    risks: list[str] = Field(default_factory=list)


class AdditionalSales(Schema):
    product_id: str
    quantity: int
    unit: str | None = None


class DecisionPacket(Schema):
    schema_version: Literal["1.0"] = "1.0"
    agent: Literal["marketing_management_agent"] = "marketing_management_agent"
    recipient: Literal["final_decision_maker_agent"] = "final_decision_maker_agent"
    request_id: str
    status: Literal["requires_additional_information", "no_feasible_campaign", "recommended"]
    recommended_action: str | None = None
    recommended_campaigns: list[Comparison] = Field(default_factory=list)
    comparisons: list[Comparison] = Field(default_factory=list)
    estimated_marketing_cost_inr: float | None = None
    estimated_incremental_revenue_inr: float | None = None
    estimated_net_contribution_inr: float | None = None
    estimated_additional_sales: list[AdditionalSales] = Field(default_factory=list)
    budget_compliance: bool | None = None
    inventory_compliance: bool | None = None
    margin_compliance: bool | None = None
    budget_utilisation_percent: float | None = None
    confidence: Literal["insufficient_data", "low", "medium", "high"] = "insufficient_data"
    provenance: Literal["simulation", "statistical_forecast", "mixed"] = "simulation"
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    explanation: str
    explanation_mode: Literal["deterministic", "retrieval", "local_model", "api_model"] = (
        "deterministic"
    )
    reference_topics: list[str] = Field(default_factory=list)
    reference_example_ids: list[str] = Field(default_factory=list)
    approval_status: Literal["pending"] = "pending"
    requires_human_approval: Literal[True] = True
