from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO / ".env", extra="ignore")

    # Anything unset counts as production, so a forgotten setting never opens the demo login.
    app_env: str = Field(default="production")
    public_url: str = Field(default="http://localhost:8000")

    sarvam_api_key: str = ""
    supabase_url: str = ""
    # Safe to show in the browser. The service key never is.
    supabase_publishable_key: str = ""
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
    def has_demo_login(self) -> bool:
        """Pick a made-up person instead of signing in. Never outside development."""
        return self.app_env == "development" and not self.supabase_url

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.default_tz)


@lru_cache
def get_settings() -> Settings:
    return Settings()
