from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator


class Settings(BaseModel):
    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./idtp_dev.db"
    security_pepper: str = "development-only-change-this-pepper"
    cookie_secure: bool | None = None
    session_idle_minutes: int = Field(default=30, ge=1, le=1440)
    session_absolute_hours: int = Field(default=12, ge=1, le=168)
    login_failure_limit: int = Field(default=5, ge=3, le=20)
    login_failure_window_minutes: int = Field(default=15, ge=1, le=1440)
    login_lock_minutes: int = Field(default=15, ge=1, le=1440)
    trusted_proxy_header: bool = False
    worker_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    job_lease_seconds: int = Field(default=60, ge=5, le=3600)
    job_heartbeat_seconds: int = Field(default=15, ge=1, le=120)
    log_level: str = "INFO"

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment == "production"

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.environment == "production":
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production requires PostgreSQL via psycopg 3.")
            if urlsplit(self.database_url).username != "app_runtime":
                raise ValueError("API and Worker must connect using the app_runtime database role.")
            if len(self.security_pepper) < 32 or self.security_pepper.startswith("development-only-"):
                raise ValueError(
                    "Production requires a separately generated IDTP_SECURITY_PEPPER "
                    "of at least 32 characters."
                )
            if not self.secure_cookies:
                raise ValueError("Secure cookies cannot be disabled in production.")
        return self

    @model_validator(mode="after")
    def validate_worker_timing(self) -> "Settings":
        if self.job_heartbeat_seconds * 2 >= self.job_lease_seconds:
            raise ValueError("Job heartbeat interval must be less than half the lease timeout.")
        return self


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load only explicitly supported IDTP_* environment variables."""
    return Settings(
        environment=os.getenv("IDTP_ENVIRONMENT", "development"),
        database_url=os.getenv("IDTP_DATABASE_URL", "sqlite:///./idtp_dev.db"),
        security_pepper=os.getenv("IDTP_SECURITY_PEPPER", "development-only-change-this-pepper"),
        cookie_secure=_bool_env("IDTP_COOKIE_SECURE", None) if os.getenv("IDTP_COOKIE_SECURE") is not None else None,
        session_idle_minutes=os.getenv("IDTP_SESSION_IDLE_MINUTES", 30),
        session_absolute_hours=os.getenv("IDTP_SESSION_ABSOLUTE_HOURS", 12),
        login_failure_limit=os.getenv("IDTP_LOGIN_FAILURE_LIMIT", 5),
        login_failure_window_minutes=os.getenv("IDTP_LOGIN_FAILURE_WINDOW_MINUTES", 15),
        login_lock_minutes=os.getenv("IDTP_LOGIN_LOCK_MINUTES", 15),
        trusted_proxy_header=_bool_env("IDTP_TRUSTED_PROXY_HEADER", False),
        worker_poll_seconds=os.getenv("IDTP_WORKER_POLL_SECONDS", 2.0),
        job_lease_seconds=os.getenv("IDTP_JOB_LEASE_SECONDS", 60),
        job_heartbeat_seconds=os.getenv("IDTP_JOB_HEARTBEAT_SECONDS", 15),
        log_level=os.getenv("IDTP_LOG_LEVEL", "INFO"),
    )
