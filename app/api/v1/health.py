"""Health and readiness endpoints."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings

router = APIRouter()


class HealthChecks(BaseModel):
    """Component readiness indicators (never exposes secrets)."""

    api: Literal["up"] = "up"
    database: Literal["configured", "not_configured"]
    adaption_ai: Literal["configured", "not_configured"]


class HealthResponse(BaseModel):
    """Standard health check payload."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    checks: HealthChecks
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


def build_health_response(settings: Settings) -> HealthResponse:
    """Construct a safe health response from active configuration."""
    return HealthResponse(
        service="shoppilot-backend",
        version=settings.app_version,
        environment=settings.environment,
        checks=HealthChecks(
            api="up",
            database="configured" if settings.database_configured else "not_configured",
            adaption_ai="configured" if settings.adaption_configured else "not_configured",
        ),
    )


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return service liveness and non-sensitive dependency configuration status."""
    return build_health_response(settings)
