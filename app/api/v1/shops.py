"""FastAPI router for shop registration, profile management, and memberships."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    AuthenticatedUser,
    ShopContext,
    get_current_user,
    require_shop_member,
)
from app.schemas.shop import (
    ShopCreate,
    ShopMemberResponse,
    ShopMemberUpsert,
    ShopResponse,
    ShopUpdate,
)
from app.services.shop_service import ShopService

router = APIRouter(prefix="/shops", tags=["shops"])


@router.post("", response_model=ShopResponse, status_code=status.HTTP_201_CREATED)
def create_shop(
    payload: ShopCreate,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ShopResponse:
    """Register a new shop and assign the authenticated user as owner."""
    return ShopService.create_shop(db, owner_user_id=current_user.user_id, payload=payload)


@router.get("", response_model=list[ShopResponse])
def list_my_shops(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ShopResponse]:
    """List shops the authenticated user belongs to."""
    return ShopService.list_user_shops(db, user_id=current_user.user_id)


@router.get("/{shop_id}", response_model=ShopResponse)
def get_shop(
    ctx: Annotated[ShopContext, Depends(require_shop_member())],
) -> ShopResponse:
    """Return details for a shop the user belongs to."""
    return ShopService.get_shop_response(ctx.shop, ctx.membership)


@router.patch("/{shop_id}", response_model=ShopResponse)
def update_shop(
    payload: ShopUpdate,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> ShopResponse:
    """Update a shop profile (owner or manager only)."""
    return ShopService.update_shop(
        db,
        shop=ctx.shop,
        membership=ctx.membership,
        payload=payload,
    )


@router.get("/{shop_id}/members", response_model=list[ShopMemberResponse])
def list_shop_members(
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner", "manager")))],
    db: Annotated[Session, Depends(get_db)],
) -> list[ShopMemberResponse]:
    """List memberships for a shop (owner or manager only)."""
    members = ShopService.list_members(db, shop_id=ctx.shop.id)
    return [ShopMemberResponse.model_validate(m) for m in members]


@router.post(
    "/{shop_id}/members",
    response_model=ShopMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def upsert_shop_member(
    payload: ShopMemberUpsert,
    ctx: Annotated[ShopContext, Depends(require_shop_member(("owner",)))],
    db: Annotated[Session, Depends(get_db)],
) -> ShopMemberResponse:
    """Add or update a shop member's role (owner only)."""
    member = ShopService.upsert_member(db, shop_id=ctx.shop.id, payload=payload)
    return ShopMemberResponse.model_validate(member)
