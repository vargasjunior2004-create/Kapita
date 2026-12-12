"""Application settings loaded from environment variables."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the backend service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AppCredito API"
    app_env: str = Field(default="development", alias="APP_ENV")
    app_debug: bool = Field(default=False, alias="APP_DEBUG")
    api_v1_prefix: str = "/api/v1"
    frontend_dist_dir: str | None = Field(default=None, alias="FRONTEND_DIST_DIR")

    database_url: str = Field(
        default="postgresql+psycopg://appcredito:appcredito@db:5432/appcredito",
        alias="DATABASE_URL",
    )
    database_echo: bool = Field(default=False, alias="DATABASE_ECHO")
    # Privileged owner connection for Alembic and bootstrap; DATABASE_URL is the
    # restricted runtime role that row level security applies to.
    migration_database_url: str | None = Field(default=None, alias="MIGRATION_DATABASE_URL")

    cors_origins: str = Field(
        default="http://localhost:5173",
        alias="CORS_ORIGINS",
    )

    # Authentication. Always override the secret outside local development.
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-me",
        alias="JWT_SECRET_KEY",
        min_length=32,
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = Field(
        default="HS256",
        alias="JWT_ALGORITHM",
    )
    access_token_expire_minutes: int = Field(
        default=30,
        alias="ACCESS_TOKEN_EXPIRE_MINUTES",
        ge=1,
        le=1440,
    )
    refresh_token_expire_days: int = Field(
        default=14,
        alias="REFRESH_TOKEN_EXPIRE_DAYS",
        ge=1,
        le=90,
    )
    password_min_length: int = Field(
        default=12,
        alias="PASSWORD_MIN_LENGTH",
        ge=12,
        le=128,
    )
    login_rate_limit_enabled: bool = Field(default=False, alias="LOGIN_RATE_LIMIT_ENABLED")

    # Bootstrap credentials for the first platform admin (optional).
    platform_admin_email: str | None = Field(
        default=None,
        alias="PLATFORM_ADMIN_EMAIL",
    )
    platform_admin_password: str | None = Field(
        default=None,
        alias="PLATFORM_ADMIN_PASSWORD",
    )
    platform_admin_full_name: str = Field(
        default="Administrador de plataforma",
        alias="PLATFORM_ADMIN_FULL_NAME",
    )

    @property
    def owner_database_url(self) -> str:
        """Connection used for migrations and bootstrap, falling back to the runtime URL."""
        return self.migration_database_url or self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a cleaned list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        """Whether the service is running in a production environment."""
        return self.app_env.strip().lower() in {"production", "prod"}

    @property
    def uses_insecure_jwt_secret(self) -> bool:
        """Whether the JWT secret is still the local development default."""
        return self.jwt_secret_key == "dev-only-insecure-secret-change-me"

    def validate_production(self) -> None:
        """Reject unsafe production settings before the API or migrations start."""
        if not self.is_production:
            return
        if self.uses_insecure_jwt_secret:
            raise RuntimeError("JWT_SECRET_KEY must not use the development default in production.")
        if self.app_debug or self.database_echo:
            raise RuntimeError(
                "APP_DEBUG and DATABASE_ECHO must be disabled in production "
                f"(APP_DEBUG={self.app_debug}, DATABASE_ECHO={self.database_echo})."
            )
        origins = self.cors_origin_list
        if not origins:
            raise RuntimeError("CORS_ORIGINS must contain at least one HTTPS origin in production.")
        for origin in origins:
            try:
                parsed = urlsplit(origin)
                port = parsed.port
            except ValueError as exc:
                raise RuntimeError("CORS_ORIGINS contains an invalid origin.") from exc
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                or "*" in parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or port == 0
            ):
                raise RuntimeError("CORS_ORIGINS must contain only HTTPS origins in production.")


settings = Settings()
