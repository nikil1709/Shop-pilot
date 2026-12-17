"""FastAPI router for the non-mutating Business Decision Lab."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import ShopContext, require_shop_member
from app.schemas.simulations import SimulationCreateRequest, SimulationResponse
from app.services.simulation_service import SimulationService

router = APIRouter(prefix="/shops/{shop_id}/simulations", tags=["simulations"])


@router.post("", response_model=SimulationResponse)
def run_simulation(
    payload: SimulationCreateRequest,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> SimulationResponse:
    """Run a non-mutating what-if procurement and demand scenario."""
    return SimulationService.run_simulation(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.user_id,
        payload=payload,
    )


@router.get("", response_model=list[SimulationResponse])
def list_simulations(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[SimulationResponse]:
    """List saved what-if simulation runs for the authorized shop."""
    return SimulationService.list_simulations(db, shop_id=ctx.shop.id, limit=limit)
