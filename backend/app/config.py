"""Application settings, read once from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore", frozen=True)

    database_url: str = Field(
        default="postgresql+psycopg://intake:intake@127.0.0.1:5433/intake",
        description="SQLAlchemy URL of the PostgreSQL database.",
    )
    cors_origins: str = Field(
        default="http://localhost:3010",
        description="Comma-separated list of allowed browser origins.",
    )
    # Signs the access tokens. Must be long and random; anyone who has it can sign in as anyone.
    jwt_secret: str | None = None
    access_token_minutes: int = Field(default=720, ge=5, le=10080)
    intake_extractor: Literal["openai", "fake"] = "fake"
    openai_api_key: str | None = None
    openai_model: str | None = None
    agent_max_turns: int = Field(default=12, ge=1, le=50)
    agent_timeout_seconds: int = Field(default=120, ge=5, le=600)
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    max_pages: int = Field(default=20, ge=1, le=100)
    max_concurrent_intakes: int = Field(default=3, ge=1, le=20)

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        """Hosts such as Railway give `postgresql://`; SQLAlchemy needs the driver name."""
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def check_ready(self) -> None:
        """Fail fast at startup when a required secret is missing."""
        if not self.jwt_secret or len(self.jwt_secret) < MIN_JWT_SECRET_LENGTH:
            raise RuntimeError(
                f"JWT_SECRET must be set to a random value of at least {MIN_JWT_SECRET_LENGTH} "
                "characters."
            )
        if self.intake_extractor == "openai" and not self.openai_api_key:
            raise RuntimeError("INTAKE_EXTRACTOR=openai needs OPENAI_API_KEY to be set.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
