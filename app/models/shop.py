"""Shop and membership ORM models."""

import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Shop(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Retail shop tenant entity."""

    __tablename__ = "shops"
    __table_args__ = (
        CheckConstraint(
            "shop_type IN ('kirana', 'grocery', 'stationery', 'clothing', 'other')",
            name="valid_shop_type",
        ),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    shop_type: Mapped[str] = mapped_column(String(32), nullable=False, default="kirana")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="en-IN")
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    members: Mapped[list["ShopMember"]] = relationship(
        back_populates="shop",
        cascade="all, delete-orphan",
    )


class ShopMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Associates an authenticated user UUID with a shop and role."""

    __tablename__ = "shop_members"
    __table_args__ = (
        UniqueConstraint("shop_id", "user_id"),
        CheckConstraint("role IN ('owner', 'manager', 'staff')", name="valid_member_role"),
    )

    shop_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="owner")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    shop: Mapped[Shop] = relationship(back_populates="members")
