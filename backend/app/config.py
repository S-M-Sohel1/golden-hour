"""Settings, read once from the environment."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    city_url: str = "http://localhost:12027"
    city_key: str
    llm_base_url: str
    llm_api_key: str
    llm_model_fast: str
    llm_model_strong: str
    database_url: str
    session_secret: str
    # Logins made at the first start. Leave empty to make none.
    admin_email: str = "admin@goldenhour.app"
    admin_password: str = ""
    demo_bank_password: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
