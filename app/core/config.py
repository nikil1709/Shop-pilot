"""Environment-backed application configuration."""

from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="ShopPilot AI Backend")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_v1_prefix: str = Field(default="/api/v1")

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Database & Supabase Auth
    database_url: str | None = Field(
        default=None,
        repr=False,
        validation_alias=AliasChoices(
            "database_url", "SHOPPILOT_STORAGE_POSTGRES_URL", "POSTGRES_URL"
        ),
    )
    database_echo: bool = Field(default=False)
    supabase_url: str | None = Field(default=None)
    supabase_anon_key: str | None = Field(default=None, repr=False)
    supabase_jwt_secret: str | None = Field(default=None, repr=False)
    supabase_jwt_audience: str = Field(default="authenticated")
    auth_dev_bypass: bool = Field(default=False)
    write_requests_per_minute: int = Field(default=120, ge=1, le=10000)

    @field_validator("database_url")
    @classmethod
    def select_psycopg_driver(cls, value: str | None) -> str | None:
        if value and value.startswith(("postgres://", "postgresql://")):
            return "postgresql+psycopg://" + value.split("://", 1)[1]
        return value

    # Adaption AI (Phase 8+)
    adaption_api_key: str | None = Field(default=None, repr=False)
    local_qwen_reviews: bool = False
    customer_model: str = ""
    finance_model: str = ""
    specialist_chat_url: str = Field(default="", repr=False)
    specialist_api_key: str | None = Field(default=None, repr=False)

    @field_validator("specialist_chat_url")
    @classmethod
    def validate_specialist_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        url = urlsplit(value.strip())
        if value.strip() and (
            not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or not (
                url.scheme == "https"
                or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})
            )
        ):
            raise ValueError("Use HTTPS or loopback HTTP without credentials or query strings")
        return value.strip()

    adaption_model: str = Field(default="qwen3.5-397b")
    adaption_timeout_seconds: int = Field(default=20, ge=1, le=120)

    # Multi-Agent Orchestration Limits (Phase 7+)
    agent_timeout_seconds: int = Field(default=15, ge=1, le=120)
    agent_max_retries: int = Field(default=2, ge=0, le=5)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Support comma-separated CORS origins in environment variables."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Validate browser origins and keep development settings out of production."""
        for origin in self.cors_origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or "*" in origin
                or parsed.username is not None
                or origin != f"{parsed.scheme}://{parsed.netloc}"
            ):
                raise ValueError("CORS origins must be exact HTTP or HTTPS origins.")
        environment = self.environment.lower()
        if self.auth_dev_bypass and environment not in {"development", "test"}:
            raise ValueError("auth_dev_bypass is restricted to development and test.")
        if environment == "production":
            if self.database_echo or self.log_level.upper() in {"DEBUG", "TRACE"}:
                raise ValueError("Debug and SQL echo logging are disabled in production.")
            secret = self.supabase_jwt_secret
            if secret and (
                len(secret.encode()) < 32
                or secret.endswith("change-in-production")
                or secret.startswith("replace-with-")
            ):
                raise ValueError("Configure a strong Supabase JWT secret or use JWKS verification.")
        return self

    @property
    def database_configured(self) -> bool:
        """Return True when a database connection string is present."""
        return bool(self.database_url and self.database_url.strip())

    @property
    def adaption_configured(self) -> bool:
        """Return True when an Adaption API key is configured."""
        return bool(self.adaption_api_key and self.adaption_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
