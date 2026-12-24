from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = Field(default="development")
    public_url: str = Field(default="http://localhost:8000")

    # Akshat fills these on his pass.
    sarvam_api_key: str = ""
    supabase_url: str = ""
    supabase_service_key: str = ""
    database_url: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    encryption_key: str = ""

    # Calendar module falls back to the mock when the Google client isn't wired up.
    calendar_provider: str = Field(default="mock")  # mock | google

    # Scheduler.
    scheduler_tick_minutes: int = Field(default=15)
    daily_nudge_limit: int = Field(default=1)

    # Quiet hours (24h local). A nudge never lands between these.
    quiet_hours_start: int = Field(default=22)  # 10pm
    quiet_hours_end: int = Field(default=8)  # 8am

    # Default timezone for the demo until users set their own.
    default_tz: str = Field(default="Asia/Kolkata")

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.default_tz)


@lru_cache
def get_settings() -> Settings:
    return Settings()
