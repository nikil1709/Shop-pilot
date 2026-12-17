"""Shared test fixtures for isolated database and JWT-authenticated FastAPI clients."""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.database import create_engine_from_url, get_db
from app.main import create_app
from app.models import Base

TEST_JWT_SECRET = "test-supabase-jwt-secret-at-least-32-bytes-long"


def make_supabase_jwt(
    user_id: uuid.UUID,
    *,
    secret: str = TEST_JWT_SECRET,
    audience: str = "authenticated",
    email: str = "owner@shoppilot.test",
    expires_delta: timedelta = timedelta(hours=1),
) -> str:
    """Mint a signed HS256 JWT matching Supabase Auth claims."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "aud": audience,
        "email": email,
        "role": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session]:
    """Provide an isolated SQLite database session with all 18 tables and FK checks enabled."""
    db_file = tmp_path / "test_shoppilot.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine_from_url(db_url)
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session, tmp_path: Path) -> Generator[TestClient]:
    """Provide a TestClient wired to the isolated test DB and test JWT secret."""
    db_file = tmp_path / "test_shoppilot.db"
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        supabase_jwt_secret=TEST_JWT_SECRET,
        supabase_jwt_audience="authenticated",
        auth_dev_bypass=False,
    )
    app = create_app(settings)

    def _override_get_db() -> Generator[Session]:
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
