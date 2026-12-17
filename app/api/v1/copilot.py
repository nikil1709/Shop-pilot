"""FastAPI router for the read-only Business Copilot (English & Tamil)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.agents import CopilotAskRequest, CopilotResponse
from app.services.copilot_service import CopilotService

router = APIRouter(prefix="/shops/{shop_id}/copilot", tags=["copilot"])


@router.post("/ask", response_model=CopilotResponse)
def ask_copilot(
    payload: CopilotAskRequest,
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopilotResponse:
    """Answer read-only shop-owner business questions in English or Tamil."""
    return CopilotService.ask(
        db,
        shop_id=ctx.shop.id,
        payload=payload,
        settings=settings,
    )
