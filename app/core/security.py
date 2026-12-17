"""Supabase JWT authentication and tenant-scoped shop authorization."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError, PyJWKClient
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.shop import Shop, ShopMember

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=8)
def _key_set(issuer: str) -> PyJWKClient:
    return PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=5)


class AuthenticatedUser(BaseModel):
    """Verified user identity extracted from a Supabase JWT."""

    user_id: uuid.UUID
    email: str | None = None
    role: str | None = None


@dataclass(frozen=True)
class ShopContext:
    """Authorized shop and active membership for the current request."""

    shop: Shop
    membership: ShopMember
    user: AuthenticatedUser


def decode_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Verify and decode a Supabase-issued JWT into an AuthenticatedUser."""
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token header.",
        ) from exc

    alg = header.get("alg")
    if alg not in ("HS256", "RS256", "ES256"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported authentication token algorithm.",
        )
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
    signing_key: object

    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="JWT verification is not configured.",
            )
        signing_key = settings.supabase_jwt_secret
        algorithms = [alg]
    else:
        if not issuer:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="JWKS verification is not configured.",
            )
        try:
            signing_key = _key_set(issuer).get_signing_key_from_jwt(token).key
        except Exception as exc:  # pragma: no cover - network JWKS fallback
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to resolve token signing key.",
            ) from exc
        algorithms = [alg]

    try:
        payload = jwt.decode(
            token,
            signing_key,  # type: ignore[arg-type]
            algorithms=algorithms,
            audience=settings.supabase_jwt_audience,
            issuer=issuer,
            options={"require": ["exp", "sub"]},
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject is missing.",
        )

    try:
        user_uuid = uuid.UUID(str(sub))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject is not a valid UUID.",
        ) from exc

    return AuthenticatedUser(
        user_id=user_uuid,
        email=payload.get("email"),
        role=payload.get("role"),
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_dev_user_id: Annotated[str | None, Header(alias="X-Dev-User-Id")] = None,
) -> AuthenticatedUser:
    """Resolve authenticated user from Bearer JWT or explicit local dev header."""
    if credentials is not None and credentials.credentials:
        user = decode_supabase_jwt(credentials.credentials, settings)
    elif (
        settings.auth_dev_bypass
        and settings.environment.lower() in {"development", "test"}
        and x_dev_user_id
    ):
        try:
            user = AuthenticatedUser(user_id=uuid.UUID(x_dev_user_id), role="authenticated")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="X-Dev-User-Id must be a valid UUID.",
            ) from exc

    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        request.app.state.write_rate_limit.check(user.user_id)
    return user


def require_shop_member(
    allowed_roles: tuple[str, ...] = ("owner", "manager", "staff"),
) -> Callable[..., ShopContext]:
    """Build a FastAPI dependency enforcing active shop membership and role."""

    def _dependency(
        shop_id: uuid.UUID,
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
        db: Annotated[Session, Depends(get_db)],
    ) -> ShopContext:
        stmt = (
            select(Shop, ShopMember)
            .join(ShopMember, ShopMember.shop_id == Shop.id)
            .where(
                Shop.id == shop_id,
                Shop.is_active.is_(True),
                ShopMember.user_id == current_user.user_id,
                ShopMember.is_active.is_(True),
            )
        )
        row = db.execute(stmt).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for this shop.",
            )

        shop, membership = row
        if membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this shop action.",
            )

        return ShopContext(shop=shop, membership=membership, user=current_user)

    return _dependency
