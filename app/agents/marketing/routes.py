"""Shop-scoped marketing API using existing membership authentication."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.models.marketing import MarketingObservation
from app.services.snapshot_service import SnapshotService

from .adapter import apply_inventory_snapshot
from .agent import decide
from .calculations import campaign_metrics, evaluate_promotion
from .forecasting import forecast
from .schemas import (
    Analyze,
    Campaign,
    CampaignResult,
    DecisionPacket,
    DecisionRequest,
    ForecastRequest,
    ForecastResponse,
    Promotion,
    PromotionResult,
    Schema,
)
from .tools import AnalyzeQuestion, ToolResult, route_question

router = APIRouter(prefix="/api/marketing", tags=["marketing"])
shop = APIRouter()
Member = Annotated[ShopContext, Depends(require_shop_member())]
Manager = Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))]
DB = Annotated[Session, Depends(get_db)]


class CampaignHistory(Schema):
    campaigns: list[CampaignResult]


class MarketingMetrics(Schema):
    campaign_count: int
    provenance: Literal["historical_observation", "fictional_demo"] | None
    spend_paise: int | None
    attributed_revenue_paise: int | None
    net_contribution_paise: int | None
    roas: float | None
    cac_paise: float | None
    conversion_percent: float | None


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "schema_version": "1.0"}


@shop.post("/analyze", response_model=list[CampaignResult])
def analyze(payload: Analyze, ctx: Member):
    return [campaign_metrics(campaign) for campaign in payload.campaigns]


@shop.post("/forecast", response_model=ForecastResponse)
def make_forecast(payload: ForecastRequest, ctx: Member):
    return forecast(payload)


@shop.post("/evaluate-discount", response_model=PromotionResult)
def evaluate_discount(payload: Promotion, ctx: Member):
    return evaluate_promotion(payload)


@shop.post("/agent-decision", response_model=DecisionPacket)
@shop.post("/recommend", response_model=DecisionPacket)
@shop.post("/optimize-budget", response_model=DecisionPacket)
def recommend(payload: DecisionRequest, ctx: Member, db: DB, use_shop_inventory: bool = False):
    if use_shop_inventory:
        payload = apply_inventory_snapshot(
            payload, SnapshotService.build_snapshot(db, shop_id=ctx.shop.id)
        )
    if payload.business_id is not None and payload.business_id != str(ctx.shop.id):
        raise HTTPException(422, "business_id must match the authorised shop")
    return decide(payload)


@shop.post("/compare-strategies", response_model=DecisionPacket)
def compare_strategies(payload: DecisionRequest, ctx: Member):
    if payload.business_id is not None and payload.business_id != str(ctx.shop.id):
        raise HTTPException(422, "business_id must match the authorised shop")
    return decide(payload, compare_only=True)


@shop.post("/ask", response_model=ToolResult)
def ask(payload: AnalyzeQuestion, ctx: Member):
    if (
        payload.decision
        and payload.decision.business_id is not None
        and payload.decision.business_id != str(ctx.shop.id)
    ):
        raise HTTPException(422, "business_id must match the authorised shop")
    return route_question(payload)


@shop.put("/campaigns/{campaign_id}", response_model=CampaignResult)
def record_campaign(campaign_id: uuid.UUID, payload: Campaign, ctx: Manager, db: DB):
    # Derive the key within the tenant so retries and cross-shop IDs stay independent.
    key = uuid.uuid5(ctx.shop.id, str(campaign_id))
    measurement = payload.model_dump(mode="json")
    row = db.get(MarketingObservation, key)
    if row is None:
        db.add(MarketingObservation(id=key, shop_id=ctx.shop.id, measurement=measurement))
    else:
        row.measurement = measurement
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        row = db.get(MarketingObservation, key)
        if row is None or row.measurement != measurement:
            raise HTTPException(409, "Conflicting campaign import. Retry the update.") from exc
    return campaign_metrics(payload)


def _stored_campaigns(ctx: ShopContext, db: Session, *, limit: int | None = None):
    statement = (
        select(MarketingObservation.measurement)
        .where(MarketingObservation.shop_id == ctx.shop.id)
        .order_by(MarketingObservation.updated_at.desc(), MarketingObservation.id)
    )
    if limit is not None:
        statement = statement.limit(limit)
    return (Campaign.model_validate(row) for row in db.scalars(statement))


@shop.get("/campaigns", response_model=CampaignHistory)
def campaign_history(ctx: Member, db: DB):
    return CampaignHistory(
        campaigns=[campaign_metrics(campaign) for campaign in _stored_campaigns(ctx, db, limit=100)]
    )


@shop.get("/metrics", response_model=MarketingMetrics)
def metrics(ctx: Member, db: DB):
    campaigns = list(_stored_campaigns(ctx, db))
    actual = [item for item in campaigns if item.provenance == "historical_observation"]
    campaigns = actual or campaigns
    results = [campaign_metrics(campaign) for campaign in campaigns]

    def total(records, key):
        values = [getattr(record, key) for record in records]
        return sum(values) if values and None not in values else None

    def rate(numerator, denominator, scale=1):
        return numerator * scale / denominator if numerator is not None and denominator else None

    spend = total(campaigns, "spend_paise")
    revenue = total(campaigns, "attributed_revenue_paise")
    return MarketingMetrics(
        campaign_count=len(campaigns),
        provenance=campaigns[0].provenance if campaigns else None,
        spend_paise=spend,
        attributed_revenue_paise=revenue,
        net_contribution_paise=total(results, "net_contribution_paise"),
        roas=rate(revenue, spend),
        cac_paise=rate(spend, total(campaigns, "new_customers")),
        conversion_percent=rate(total(campaigns, "conversions"), total(campaigns, "clicks"), 100),
    )


router.include_router(shop, prefix="/shops/{shop_id}")
router.include_router(shop)
