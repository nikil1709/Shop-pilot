"""Service layer for shop registration, updates, and membership rules."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.shop import Shop, ShopMember
from app.repositories.shop_repository import ShopRepository
from app.schemas.shop import ShopCreate, ShopMemberUpsert, ShopResponse, ShopUpdate


class ShopService:
    """Coordinates shop lifecycle and tenant membership invariants."""

    @staticmethod
    def _to_response(shop: Shop, role: str) -> ShopResponse:
        return ShopResponse(
            id=shop.id,
            name=shop.name,
            shop_type=shop.shop_type,
            currency=shop.currency,
            locale=shop.locale,
            address=shop.address,
            phone=shop.phone,
            is_active=shop.is_active,
            role=role,
            created_at=shop.created_at,
            updated_at=shop.updated_at,
        )

    @classmethod
    def create_shop(
        cls,
        db: Session,
        *,
        owner_user_id: uuid.UUID,
        payload: ShopCreate,
    ) -> ShopResponse:
        """Create a new shop and assign the creator as owner."""
        shop, member = ShopRepository.create_with_owner(
            db,
            owner_user_id=owner_user_id,
            name=payload.name.strip(),
            shop_type=payload.shop_type,
            currency=payload.currency.upper(),
            locale=payload.locale,
            address=payload.address,
            phone=payload.phone,
        )
        return cls._to_response(shop, member.role)

    @classmethod
    def list_user_shops(cls, db: Session, *, user_id: uuid.UUID) -> list[ShopResponse]:
        """List shops accessible to the authenticated user."""
        rows = ShopRepository.list_for_user(db, user_id=user_id)
        return [cls._to_response(shop, member.role) for shop, member in rows]

    @classmethod
    def get_shop_response(cls, shop: Shop, membership: ShopMember) -> ShopResponse:
        """Serialize an authorized shop and the caller's role."""
        return cls._to_response(shop, membership.role)

    @classmethod
    def update_shop(
        cls,
        db: Session,
        *,
        shop: Shop,
        membership: ShopMember,
        payload: ShopUpdate,
    ) -> ShopResponse:
        """Update shop profile fields."""
        updates = payload.model_dump(exclude_unset=True)
        if "name" in updates and isinstance(updates["name"], str):
            updates["name"] = updates["name"].strip()
        if "currency" in updates and isinstance(updates["currency"], str):
            updates["currency"] = updates["currency"].upper()
        updated = ShopRepository.update(db, shop=shop, updates=updates)
        return cls._to_response(updated, membership.role)

    @staticmethod
    def list_members(db: Session, *, shop_id: uuid.UUID) -> list[ShopMember]:
        """List shop members."""
        return ShopRepository.list_members(db, shop_id=shop_id)

    @staticmethod
    def upsert_member(
        db: Session,
        *,
        shop_id: uuid.UUID,
        payload: ShopMemberUpsert,
    ) -> ShopMember:
        """Add or update a shop member while protecting against losing the last owner."""
        existing = ShopRepository.get_member(db, shop_id=shop_id, user_id=payload.user_id)
        if existing is not None:
            is_demoting_owner = (
                existing.role == "owner"
                and existing.is_active
                and (payload.role != "owner" or not payload.is_active)
            )
            if is_demoting_owner and ShopRepository.count_active_owners(db, shop_id=shop_id) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot remove or demote the last active shop owner.",
                )
            existing.role = payload.role
            existing.is_active = payload.is_active
            return ShopRepository.save_member(db, existing)

        member = ShopMember(
            shop_id=shop_id,
            user_id=payload.user_id,
            role=payload.role,
            is_active=payload.is_active,
        )
        return ShopRepository.save_member(db, member)
