"""AI orchestration, recommendation, approval, and simulation ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin

JSONDict = JSON().with_variant(JSONB(), "postgresql")
JSONList = JSON().with_variant(JSONB(), "postgresql")


class AgentRun(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Lifecycle record for a multi-agent analysis execution."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'partial_failure', 'failed')",
            name="valid_agent_run_status",
        ),
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    snapshot_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    trigger_source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class AgentFinding(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Structured finding produced by an individual AI agent."""

    __tablename__ = "agent_findings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ok', 'partial', 'failed')",
            name="valid_finding_status",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="valid_finding_confidence",
        ),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_name: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    structured_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONDict,
        nullable=False,
        default=dict,
    )
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONList, nullable=False, default=list)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3),
        nullable=False,
        default=Decimal("0.000"),
    )
    uncertainty_notes: Mapped[list[str]] = mapped_column(JSONList, nullable=False, default=list)
    missing_data: Mapped[list[str]] = mapped_column(JSONList, nullable=False, default=list)


class Recommendation(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Explainable recommendation surfaced to the shop owner."""

    __tablename__ = "recommendations"
    __table_args__ = (
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="valid_recommendation_confidence",
        ),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_name: Mapped[str] = mapped_column(String(48), nullable=False)
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_facts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONList,
        nullable=False,
        default=list,
    )
    estimated_effect: Mapped[dict[str, Any]] = mapped_column(JSONDict, nullable=False, default=dict)
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3),
        nullable=False,
        default=Decimal("0.000"),
    )
    uncertainty_notes: Mapped[list[str]] = mapped_column(JSONList, nullable=False, default=list)
    missing_data: Mapped[list[str]] = mapped_column(JSONList, nullable=False, default=list)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ActionPlan(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Unified, optimizer-verified action plan awaiting owner approval."""

    __tablename__ = "action_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', "
            "'partially_approved', 'rejected', 'executed')",
            name="valid_action_plan_status",
        ),
        CheckConstraint("total_proposed_spend >= 0", name="non_negative_proposed_spend"),
        CheckConstraint("feasible_spend >= 0", name="non_negative_feasible_spend"),
        CheckConstraint("remaining_cash >= 0", name="non_negative_remaining_cash"),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_approval")
    total_proposed_spend: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    feasible_spend: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    remaining_cash: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    narrative_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    optimizer_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONDict,
        nullable=False,
        default=dict,
    )

    items: Mapped[list["ActionPlanItem"]] = relationship(
        back_populates="action_plan",
        cascade="all, delete-orphan",
    )


class ActionPlanItem(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Concrete executable line item within an action plan."""

    __tablename__ = "action_plan_items"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'executed')",
            name="valid_action_plan_item_status",
        ),
        CheckConstraint("recommended_qty >= 0", name="non_negative_recommended_qty"),
        CheckConstraint("unit_price >= 0", name="non_negative_plan_unit_price"),
        CheckConstraint("line_cost >= 0", name="non_negative_plan_line_cost"),
    )

    action_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("action_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    recommended_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    line_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    priority_reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    execution_result: Mapped[dict[str, Any] | None] = mapped_column(JSONDict, nullable=True)

    action_plan: Mapped[ActionPlan] = relationship(back_populates="items")


class ApprovalEvent(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Immutable audit record of an owner's approval or rejection decision."""

    __tablename__ = "approval_events"
    __table_args__ = (
        UniqueConstraint("shop_id", "idempotency_key"),
        CheckConstraint("decision IN ('approved', 'rejected')", name="valid_approval_decision"),
    )

    action_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("action_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action_plan_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("action_plan_items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)


class SimulationRun(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    """Persisted non-mutating Business Decision Lab scenario simulation."""

    __tablename__ = "simulation_runs"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    input_parameters: Mapped[dict[str, Any]] = mapped_column(JSONDict, nullable=False, default=dict)
    output_summary: Mapped[dict[str, Any]] = mapped_column(JSONDict, nullable=False, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
