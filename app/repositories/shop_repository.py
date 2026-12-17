"""Repository queries for shops and shop memberships."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.shop import Shop, ShopMember


class ShopRepository:
    """Data-access layer for shops and shop_members."""

    @staticmethod
    def create_with_owner(
        db: Session,
        *,
        owner_user_id: uuid.UUID,
        name: str,
        shop_type: str,
        currency: str,
        locale: str,
        address: str | None,
        phone: str | None,
    ) -> tuple[Shop, ShopMember]:
        """Create a shop and its initial owner membership atomically."""
        shop = Shop(
            name=name,
            shop_type=shop_type,
            currency=currency,
            locale=locale,
            address=address,
            phone=phone,
        )
        db.add(shop)
        db.flush()

        member = ShopMember(
            shop_id=shop.id,
            user_id=owner_user_id,
            role="owner",
            is_active=True,
        )
        db.add(member)
        db.commit()
        db.refresh(shop)
        db.refresh(member)
        return shop, member

    @staticmethod
    def list_for_user(db: Session, *, user_id: uuid.UUID) -> list[tuple[Shop, ShopMember]]:
        """Return all active shops that the user belongs to."""
        stmt = (
            select(Shop, ShopMember)
            .join(ShopMember, ShopMember.shop_id == Shop.id)
            .where(
                Shop.is_active.is_(True),
                ShopMember.user_id == user_id,
                ShopMember.is_active.is_(True),
            )
            .order_by(Shop.created_at.asc())
        )
        return [(row[0], row[1]) for row in db.execute(stmt).all()]

    @staticmethod
    def update(db: Session, *, shop: Shop, updates: dict[str, object]) -> Shop:
        """Apply validated field updates to a shop."""
        for field, value in updates.items():
            setattr(shop, field, value)
        db.add(shop)
        db.commit()
        db.refresh(shop)
        return shop

    @staticmethod
    def list_members(db: Session, *, shop_id: uuid.UUID) -> list[ShopMember]:
        """List all memberships for a shop."""
        stmt = (
            select(ShopMember)
            .where(ShopMember.shop_id == shop_id)
            .order_by(ShopMember.created_at.asc())
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_member(
        db: Session,
        *,
        shop_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ShopMember | None:
        """Fetch an existing membership record for a user in a shop."""
        stmt = select(ShopMember).where(
            ShopMember.shop_id == shop_id,
            ShopMember.user_id == user_id,
        )
        return db.scalar(stmt)

    @staticmethod
    def count_active_owners(db: Session, *, shop_id: uuid.UUID) -> int:
        """Count active owners of a shop."""
        stmt = select(ShopMember).where(
            ShopMember.shop_id == shop_id,
            ShopMember.role == "owner",
            ShopMember.is_active.is_(True),
        )
        return len(list(db.scalars(stmt).all()))

    @staticmethod
    def save_member(db: Session, member: ShopMember) -> ShopMember:
        """Persist a new or updated shop member."""
        db.add(member)
        db.commit()
        db.refresh(member)
        return member
