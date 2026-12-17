"""FastAPI router for initiating and inspecting multi-agent analysis runs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.agents import AgentRunResponse
from app.services.adaption_service import get_explanation_provider
from app.services.analysis_service import AnalysisService

router = APIRouter(prefix="/shops/{shop_id}/analyses", tags=["analyses"])


@router.post("", response_model=AgentRunResponse, status_code=status.HTTP_202_ACCEPTED)
def start_analysis(
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentRunResponse:
    """Load a verified shop snapshot and run the 6-agent LangGraph + OR-Tools workflow."""
    return AnalysisService.run_analysis(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        settings=settings,
        explanation_provider=get_explanation_provider(settings),
    )


@router.get("", response_model=list[AgentRunResponse])
def list_analyses(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AgentRunResponse]:
    """List multi-agent analysis runs for the authorized shop."""
    return AnalysisService.list_analyses(db, shop_id=ctx.shop.id, limit=limit)


@router.get("/{run_id}", response_model=AgentRunResponse)
def get_analysis(
    run_id: uuid.UUID,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
) -> AgentRunResponse:
    """Retrieve a specific analysis run, agent findings, recommendations, and action plan."""
    return AnalysisService.get_analysis(db, shop_id=ctx.shop.id, run_id=run_id)
