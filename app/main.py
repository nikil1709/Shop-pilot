"""FastAPI application factory for ShopPilot AI backend."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.agents.marketing.routes import router as marketing_router
from app.api.v1 import api_v1_router
from app.api.v1.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import WriteRateLimit


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    production = resolved_settings.environment.lower() == "production"
    configure_logging(resolved_settings.log_level)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="ShopPilot AI — Multi-Agent AI Workforce for Local Shops",
        openapi_url=None if production else f"{resolved_settings.api_v1_prefix}/openapi.json",
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
    )
    app.state.write_rate_limit = WriteRateLimit(resolved_settings.write_requests_per_minute)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Dev-User-Id"],
        expose_headers=["Retry-After"],
    )

    # Allow create_app(custom_settings) to inject settings in tests and callers
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    # Root liveness probe and versioned API v1 router
    app.include_router(health_router, tags=["health"])
    app.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)

    app.include_router(marketing_router)

    return app


app = create_app()
