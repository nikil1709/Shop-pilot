"""Tenant-scoped imported campaign measurements."""

from sqlalchemy import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, ShopScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class MarketingObservation(UUIDPrimaryKeyMixin, ShopScopedMixin, TimestampMixin, Base):
    __tablename__ = "marketing_observations"

    measurement: Mapped[dict] = mapped_column(JSON, nullable=False)
