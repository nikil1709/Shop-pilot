"""Pydantic v2 contracts for multi-agent workflow, OR-Tools optimizer, approvals, and Copilot."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.finance import FinanceSummaryResponse

AgentName = Literal[
    "inventory",
    "finance",
    "demand",
    "marketing",
    "procurement",
    "central_manager",
]
FindingStatus = Literal["ok", "partial", "failed"]
AgentRunStatus = Literal["pending", "running", "completed", "partial_failure", "failed"]
ActionPlanStatus = Literal[
    "draft",
    "pending_approval",
    "approved",
    "partially_approved",
    "rejected",
    "executed",
]
ActionItemStatus = Literal["pending", "approved", "rejected", "executed"]
CopilotLanguage = Literal["en", "ta", "auto"]


class SnapshotBatch(BaseModel):
    """Read-only batch state inside a BusinessSnapshot."""

    batch_id: uuid.UUID
    batch_code: str
    remaining_quantity: int = Field(ge=0)
    unit_cost: Decimal = Field(ge=Decimal("0.00"))
    expiry_date: date | None = None
    is_expired: bool = False
    days_to_expiry: int | None = None


class SnapshotProduct(BaseModel):
    """Read-only product and aggregated inventory state inside a BusinessSnapshot."""

    product_id: uuid.UUID
    sku: str
    name: str
    category: str
    unit: str
    selling_price: Decimal = Field(ge=Decimal("0.00"))
    reorder_threshold: int = Field(ge=0)
    target_stock: int = Field(ge=0)
    sellable_stock: int = Field(ge=0)
    expired_stock: int = Field(ge=0)
    expiring_soon_stock: int = Field(ge=0)
    shortage_to_target: int = Field(ge=0)
    excess_over_target: int = Field(ge=0)
    needs_reorder: bool
    is_overstocked: bool
    batches: list[SnapshotBatch] = Field(default_factory=list)


class SnapshotSupplierOption(BaseModel):
    """Read-only supplier offer for a product."""

    product_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_name: str
    unit_cost: Decimal = Field(ge=Decimal("0.00"))
    min_order_qty: int = Field(ge=1)
    pack_size: int = Field(ge=1)
    max_stock_limit: int | None = Field(default=None, ge=0)
    lead_time_days: int = Field(ge=0)
    is_preferred: bool = False


class SnapshotProductSalesHistory(BaseModel):
    """Verified historical demand summary for a single product."""

    product_id: uuid.UUID
    units_sold_period: int = Field(ge=0)
    revenue_period: Decimal = Field(ge=Decimal("0.00"))
    cogs_period: Decimal = Field(ge=Decimal("0.00"))
    daily_avg_units: Decimal = Field(ge=Decimal("0.000"))
    days_with_sales: int = Field(ge=0)
    has_history: bool


class BusinessSnapshot(BaseModel):
    """Immutable, database-verified shop snapshot passed to all analytical agents."""

    snapshot_hash: str
    shop_id: uuid.UUID
    shop_name: str
    shop_type: str
    currency: str
    locale: str
    as_of_date: date
    expiring_within_days: int = Field(ge=0)
    sales_history_days: int = Field(ge=1)
    products: list[SnapshotProduct]
    supplier_options: list[SnapshotSupplierOption]
    sales_history: list[SnapshotProductSalesHistory]
    finance: FinanceSummaryResponse
    missing_data: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    """Database fact cited to support an agent finding or recommendation."""

    entity_type: str = Field(min_length=1, max_length=64)
    entity_id: str | None = None
    fact: str = Field(min_length=1, max_length=500)


class AgentSignal(BaseModel):
    """Typed observation emitted by an analytical agent."""

    signal_type: str = Field(min_length=1, max_length=64)
    product_id: uuid.UUID | None = None
    severity: Literal["info", "warning", "critical"] = "info"
    metric_name: str = Field(min_length=1, max_length=64)
    metric_value: str
    detail: str = Field(min_length=1, max_length=500)


class AgentFindingContract(BaseModel):
    """Structured output contract every AI agent must satisfy."""

    agent_name: AgentName
    status: FindingStatus = "ok"
    summary: str = Field(min_length=1)
    signals: list[AgentSignal] = Field(default_factory=list)
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    confidence: Decimal = Field(ge=Decimal("0.000"), le=Decimal("1.000"))
    uncertainty_notes: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)


class ProcurementItemInput(BaseModel):
    """Deterministic optimizer input for one candidate product/supplier offer."""

    product_id: uuid.UUID
    product_name: str
    supplier_id: uuid.UUID
    supplier_name: str
    current_stock: int = Field(ge=0)
    target_stock: int = Field(ge=0)
    shortage: int = Field(ge=0)
    priority_score: float = Field(gt=0.0)
    unit_cost: Decimal = Field(gt=Decimal("0.00"))
    min_order_qty: int = Field(default=1, ge=1)
    pack_size: int = Field(default=1, ge=1)
    max_stock_limit: int | None = Field(default=None, ge=0)
    priority_reason: str = Field(min_length=1)


class ProcurementOptimizationRequest(BaseModel):
    """Inputs to the deterministic OR-Tools procurement optimizer."""

    total_budget: Decimal = Field(ge=Decimal("0.00"))
    minimum_cash_reserve: Decimal = Field(ge=Decimal("0.00"))
    spendable_budget: Decimal = Field(ge=Decimal("0.00"))
    items: list[ProcurementItemInput]

    @model_validator(mode="after")
    def validate_spendable_cap(self) -> "ProcurementOptimizationRequest":
        """Ensure spendable_budget never exceeds total_budget minus minimum_cash_reserve."""
        max_permitted = max(Decimal("0.00"), self.total_budget - self.minimum_cash_reserve)
        if self.spendable_budget > max_permitted:
            raise ValueError(
                "spendable_budget cannot exceed total_budget minus minimum_cash_reserve."
            )
        return self


class RecommendedPurchaseItem(BaseModel):
    """Optimizer-verified integer purchase line item."""

    product_id: uuid.UUID
    product_name: str
    supplier_id: uuid.UUID
    supplier_name: str
    recommended_qty: int = Field(ge=1)
    packs_ordered: int = Field(ge=1)
    unit_cost: Decimal = Field(ge=Decimal("0.00"))
    line_cost: Decimal = Field(ge=Decimal("0.00"))
    post_order_stock: int = Field(ge=0)
    priority_reason: str


class UnresolvedShortage(BaseModel):
    """Shortage that could not be fully covered under budget/pack/MOQ constraints."""

    product_id: uuid.UUID
    product_name: str
    requested_shortage: int = Field(ge=0)
    allocated_qty: int = Field(ge=0)
    remaining_shortage: int = Field(ge=0)
    reason: str


class ProcurementOptimizationResult(BaseModel):
    """Deterministic output from the OR-Tools procurement optimizer."""

    feasible: bool
    status: Literal["optimal", "feasible", "infeasible", "no_purchases_needed"]
    recommended_items: list[RecommendedPurchaseItem] = Field(default_factory=list)
    total_proposed_spend: Decimal = Field(ge=Decimal("0.00"))
    total_spend: Decimal = Field(ge=Decimal("0.00"))
    remaining_spendable_budget: Decimal = Field(ge=Decimal("0.00"))
    remaining_total_cash: Decimal = Field(ge=Decimal("0.00"))
    unresolved_shortages: list[UnresolvedShortage] = Field(default_factory=list)
    prioritization_reasons: list[str] = Field(default_factory=list)
    infeasibility_reason: str | None = None


class ExplainableRecommendationContract(BaseModel):
    """Explainable recommendation persisted and shown to the shop owner."""

    product_id: uuid.UUID | None = None
    agent_name: AgentName
    action_type: str = Field(min_length=1, max_length=48)
    title: str = Field(min_length=1, max_length=200)
    rationale: str = Field(min_length=1)
    supporting_facts: list[EvidenceItem] = Field(default_factory=list)
    estimated_effect: dict[str, Any] = Field(default_factory=dict)
    confidence: Decimal = Field(ge=Decimal("0.000"), le=Decimal("1.000"))
    uncertainty_notes: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    approval_required: bool = True


class ActionPlanItemDraft(BaseModel):
    """Draft line item inside a generated action plan."""

    product_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    action_type: str = Field(min_length=1, max_length=48)
    recommended_qty: int = Field(ge=0)
    unit_price: Decimal = Field(ge=Decimal("0.00"))
    line_cost: Decimal = Field(ge=Decimal("0.00"))
    priority_reason: str = Field(min_length=1)


class ActionPlanDraft(BaseModel):
    """Draft unified action plan produced by Central Manager + OR-Tools."""

    total_proposed_spend: Decimal = Field(ge=Decimal("0.00"))
    feasible_spend: Decimal = Field(ge=Decimal("0.00"))
    remaining_cash: Decimal = Field(ge=Decimal("0.00"))
    narrative_summary: str
    optimizer_metadata: dict[str, Any] = Field(default_factory=dict)
    items: list[ActionPlanItemDraft] = Field(default_factory=list)


class AgentFindingResponse(BaseModel):
    """Serialized persisted AgentFinding."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_run_id: uuid.UUID
    agent_name: str
    status: str
    summary: str
    structured_payload: dict[str, Any]
    evidence: list[dict[str, Any]]
    confidence: Decimal
    uncertainty_notes: list[str]
    missing_data: list[str]
    created_at: datetime


class RecommendationResponse(BaseModel):
    """Serialized persisted Recommendation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    agent_run_id: uuid.UUID
    product_id: uuid.UUID | None
    agent_name: str
    action_type: str
    title: str
    rationale: str
    supporting_facts: list[dict[str, Any]]
    estimated_effect: dict[str, Any]
    confidence: Decimal
    uncertainty_notes: list[str]
    missing_data: list[str]
    approval_required: bool
    created_at: datetime


class ActionPlanItemResponse(BaseModel):
    """Serialized persisted ActionPlanItem."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action_plan_id: uuid.UUID
    product_id: uuid.UUID | None
    supplier_id: uuid.UUID | None
    action_type: str
    recommended_qty: int
    unit_price: Decimal
    line_cost: Decimal
    priority_reason: str
    status: str
    execution_result: dict[str, Any] | None
    created_at: datetime


class ActionPlanResponse(BaseModel):
    """Serialized ActionPlan with items."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    agent_run_id: uuid.UUID
    status: str
    total_proposed_spend: Decimal
    feasible_spend: Decimal
    remaining_cash: Decimal
    narrative_summary: str | None
    optimizer_metadata: dict[str, Any]
    items: list[ActionPlanItemResponse]
    created_at: datetime
    updated_at: datetime


class AgentRunResponse(BaseModel):
    """Serialized AgentRun with findings, recommendations, and generated action plan."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    status: str
    snapshot_hash: str | None
    trigger_source: str
    started_at: datetime | None
    completed_at: datetime | None
    error_summary: str | None
    findings: list[AgentFindingResponse] = Field(default_factory=list)
    recommendations: list[RecommendationResponse] = Field(default_factory=list)
    action_plan: ActionPlanResponse | None = None
    created_at: datetime


class ActionPlanApprovalRequest(BaseModel):
    """Owner approval payload (full plan or selected item IDs)."""

    item_ids: list[uuid.UUID] | None = None
    reason: str | None = Field(default=None, max_length=500)


class ActionPlanRejectRequest(BaseModel):
    """Owner rejection payload."""

    reason: str = Field(min_length=1, max_length=500)


class CopilotAskRequest(BaseModel):
    """Read-only business Copilot question."""

    question: str = Field(min_length=1, max_length=1000)
    language: CopilotLanguage = "auto"


class CopilotResponse(BaseModel):
    """Structured read-only response from the Business Copilot."""

    answer: str
    language: Literal["en", "ta"]
    facts_used: list[EvidenceItem] = Field(default_factory=list)
    uncertainty_notes: list[str] = Field(default_factory=list)
    provider: str = "deterministic"
    read_only: Literal[True] = True
