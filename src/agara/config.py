from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = "postgresql+asyncpg://agara:agara@localhost:5432/agara"
    # Signs links and agent tokens, and derives the key that encrypts notes and Google tokens.
    secret_key: SecretStr = Field(min_length=32)

    public_base_url: str = "http://localhost:8000"  # what people open in a browser
    a2a_base_url: str = "http://localhost:8000"  # where our hosted agents reach each other
    calendar_mcp_url: str = "http://localhost:8100/mcp"

    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-6"

    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None

    session_days: int = 30
    ask_ttl_hours: int = 24
    reminder_after_hours: int = 12
    max_asks_per_day: int = 5  # from one agent to one other agent

    @field_validator("public_base_url", "a2a_base_url")
    @classmethod
    def _no_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
