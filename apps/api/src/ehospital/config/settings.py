"""Typed configuration. Secrets and connection URLs come from the environment."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _required_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is required; see .env.example")
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"
    # No credential is embedded in source; the value must come from the environment.
    database_url: str = Field(default_factory=lambda: _required_environment("DATABASE_URL"))
    redis_url: str = "redis://localhost:6379/0"
    minio_endpoint: str = "http://localhost:9000"
    minio_bucket: str = "ehospital"
    minio_access_key: str = Field(default="", repr=False)
    minio_secret_key: str = Field(default="", repr=False)
    secret_key: str = Field(default="", repr=False)
    # JWT signing requires a non-empty key in every environment (H1): an empty
    # HS256 key would let anyone forge access tokens.
    jwt_secret_key: str = Field(
        default_factory=lambda: _required_environment("JWT_SECRET_KEY"), repr=False
    )
    # AUTH-005: inactivity timeout is configurable between 10 and 60 minutes,
    # with a 12-hour absolute session lifetime.
    session_idle_timeout_minutes: int = Field(default=30, ge=10, le=60)
    session_absolute_hours: int = Field(default=12, ge=1, le=24)
    # Order composer modality flags (Phase 2.6). Enabled by default for the
    # synthetic OPD build; operators can disable either modality explicitly.
    order_lab_enabled: bool = True
    order_radiology_enabled: bool = True
    # Public base URL used in laboratory report QR codes; falls back to the
    # request host when unset (local development).
    lab_verification_base_url: str = ""

    @model_validator(mode="after")
    def require_production_secrets(self) -> Settings:
        if not self.jwt_secret_key:
            raise ValueError("JWT_SECRET_KEY must not be empty")
        if self.environment == "production" and not all(
            (self.secret_key, self.minio_access_key, self.minio_secret_key)
        ):
            raise ValueError(
                "SECRET_KEY, MINIO_ACCESS_KEY and MINIO_SECRET_KEY are required in production"
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
