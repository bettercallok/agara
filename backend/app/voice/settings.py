"""Settings the voice half needs. Names match .env.example."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]


class VoiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO / ".env", env_ignore_empty=True, extra="ignore")

    app_env: str = "production"
    public_url: str = "http://localhost:8000"

    sarvam_api_key: SecretStr | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    # Bulbul voices differ per model, so an empty value means "Sarvam's default".
    sarvam_voice: str | None = None

    database_url: SecretStr | None = None
    supabase_url: str | None = None
    supabase_service_key: SecretStr | None = None
    storage_bucket: str = "thoughts"
    local_files_dir: Path = REPO / "backend" / ".local" / "files"

    # Fills the demo app with a few thoughts when it starts.
    demo_data: bool = False

    guest_link_days: int = 7
    guest_replies_per_link: int = 10
    guest_page: Path = REPO / "frontend" / "dist" / "guest.html"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_voice_settings() -> VoiceSettings:
    return VoiceSettings()
