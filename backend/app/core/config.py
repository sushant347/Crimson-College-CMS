"""
Application configuration.

All settings are read from environment variables (or a local `.env` file) so
that no credential is ever hard-coded into the source tree.  A single cached
`Settings` instance is exposed via `get_settings()` / the module-level
`settings` object.
"""

import secrets
from functools import lru_cache
from typing import List

from pydantic import Field, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Values that mean "nobody has set a real key yet". Booting a production server
# with any of these would sign every JWT with a public constant.
PLACEHOLDER_SECRETS: frozenset[str] = frozenset({
    "CHANGE_ME",
    "CHANGE_ME_generate_a_real_key",
    "CHANGE_ME_super_secret_key_do_not_use_in_production",
    "secret", "changeme", "your-secret-key", "supersecret",
})


class Settings(BaseSettings):
    """Typed, validated application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    APP_NAME: str = "Campus Service Hub"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api"

    # ── Database ─────────────────────────────────────────────────────────────
    DB_USER: str = "root"
    DB_PASSWORD: str = "root"
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str = "campus_hub_db"
    DATABASE_URL: str | None = None

    # ── Security ─────────────────────────────────────────────────────────────
    SECRET_KEY: str = Field(default="CHANGE_ME", min_length=8)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    AUTH_EXPOSE_TOKENS: bool = False
    AUTH_COOKIE_SECURE: bool = True
    AUTH_COOKIE_SAMESITE: str = "lax"
    CSRF_COOKIE_NAME: str = "csh_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"

    # ── Brute-force protection ───────────────────────────────────────────────
    LOGIN_MAX_ATTEMPTS: int = Field(
        default=5, ge=1, description="Failed logins before an account is locked"
    )
    LOGIN_LOCKOUT_MINUTES: int = Field(
        default=15, ge=1, description="How long a lockout lasts"
    )
    LOGIN_ATTEMPT_WINDOW_MINUTES: int = Field(
        default=15, ge=1, description="Window over which failures are counted"
    )

    # ── CORS ─────────────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ── Email ────────────────────────────────────────────────────────────────
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "Campus Service Hub <no-reply@campushub.local>"
    EMAIL_ENABLED: bool = False
    CMS_REQUIRE_PEER_APPROVAL: bool = False
    CMS_WEBHOOK_URL: str | None = None

    @field_validator("CMS_WEBHOOK_URL")
    @classmethod
    def https_receiver(cls, value):
        from urllib.parse import urlsplit
        if value and (urlsplit(value).scheme != "https" or not urlsplit(value).hostname):
            raise ValueError("CMS_WEBHOOK_URL requires an absolute HTTPS URL")
        return value or None

    # ── Storage / business rules ─────────────────────────────────────────────
    UPLOAD_DIR: str = "uploads"
    ATTENDANCE_THRESHOLD: int = 75

    # ── Derived values ───────────────────────────────────────────────────────
    @field_validator("DEBUG", mode="before")
    @classmethod
    def _normalise_debug_mode(cls, value):
        """Accept common deployment labels while retaining strict boolean settings."""
        if isinstance(value, str):
            normalised = value.strip().lower()
            if normalised in {"production", "prod", "release"}:
                return False
            if normalised in {"development", "dev", "debug"}:
                return True
        return value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """Return an explicit URL or the legacy MySQL connection URL."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origin_list(self) -> List[str]:
        """CORS origins parsed from the comma-separated env value."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_production(self) -> bool:
        """Production is simply "not DEBUG" — one switch, no third state to get wrong."""
        return not self.DEBUG

    # ── Fail-fast validation ─────────────────────────────────────────────────
    @model_validator(mode="after")
    def _guard_production_secrets(self) -> "Settings":
        """
        Refuse to start a production server with an unsafe configuration.

        A placeholder SECRET_KEY is not a warning-level problem: every JWT the
        server issues would be forgeable by anyone who has read the repository,
        which is a complete authentication bypass. The only safe response is to
        refuse to boot, so the mistake is discovered at deploy time rather than
        after an incident.

        In DEBUG the placeholder is replaced with a random per-process key
        instead. Developers get a working server, and tokens simply stop being
        valid across restarts — which is correct, because a development key
        should never be durable.
        """
        if self.SECRET_KEY in PLACEHOLDER_SECRETS or self.SECRET_KEY.startswith("CHANGE_ME"):
            if self.is_production:
                raise ValueError(
                    "SECRET_KEY is still the placeholder value. Generate a real "
                    "key before running with DEBUG=False:\n"
                    '    python -c "import secrets; print(secrets.token_urlsafe(64))"'
                )
            object.__setattr__(self, "SECRET_KEY", secrets.token_urlsafe(64))

        if self.is_production and len(self.SECRET_KEY) < 32:
            raise ValueError(
                f"SECRET_KEY is too short for production ({len(self.SECRET_KEY)} "
                "characters). Use at least 32; 64 is recommended."
            )

        if self.is_production and "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS cannot contain a wildcard in production: the API "
                "accepts credentials, and a wildcard origin would let any site "
                "make authenticated requests on a user's behalf."
            )

        return self


@lru_cache
def get_settings() -> Settings:
    """Return a process-wide cached Settings instance."""
    return Settings()


settings = get_settings()
