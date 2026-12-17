"""SQLAlchemy 2.0 engine, session management, and declarative base."""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import DateTime, ForeignKey, MetaData, Uuid, create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base ORM class with deterministic constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """UUID primary key column mixin."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """UTC created_at and updated_at timestamp columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class ShopScopedMixin:
    """Tenant ownership foreign key column referencing shops.id."""

    shop_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def create_engine_from_url(database_url: str, *, echo: bool = False) -> Engine:
    """Create a SQLAlchemy engine configured for PostgreSQL or SQLite."""
    connect_args: dict[str, Any] = {}
    engine_options: dict[str, Any] = {}
    url = make_url(database_url)
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    elif url.drivername == "postgresql+psycopg":
        # Marketplace connection strings may include Prisma's pooler flag.
        transaction_pooler = url.port == 6543 or url.query.get("pgbouncer") == "true"
        url = url.difference_update_query(["pgbouncer"])
        if transaction_pooler:
            connect_args["prepare_threshold"] = None
            engine_options["poolclass"] = NullPool

    engine = create_engine(
        url,
        echo=echo,
        pool_pre_ping=True,
        connect_args=connect_args,
        **engine_options,
    )

    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


@lru_cache
def _get_session_factory(database_url: str, echo: bool) -> sessionmaker[Session]:
    engine = create_engine_from_url(database_url, echo=echo)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Generator[Session]:
    """Yield a transactional SQLAlchemy session per request."""
    if not settings.database_configured or not settings.database_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured.",
        )

    session_factory = _get_session_factory(settings.database_url, settings.database_echo)
    db = session_factory()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
