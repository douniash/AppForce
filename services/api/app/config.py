from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_API_ROOT = Path(__file__).resolve().parents[1]

# Local PostgreSQL (see docs/setup/postgresql.md)
DEFAULT_DATABASE_URL = "postgresql+psycopg://appforge:123456@127.0.0.1:5432/appforge"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            _REPO_ROOT / ".env",
            _API_ROOT / ".env",
            ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = DEFAULT_DATABASE_URL
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    usd_to_eur: float = 0.92
    owner_email: str = "douniash@gmail.com"
    owner_display_name: str = "Product Owner"
    default_project_budget_eur: float = 50.0
    monthly_platform_warn_eur: float = 100.0

    planner_model: str = "claude-opus-5-5"
    coder_model: str = "claude-sonnet-5-5"
    cheap_model: str = "claude-haiku-5-5"
    fallback_planner_model: str = "gpt-6.3-astra"
    fallback_coder_model: str = "gpt-6.2-sol"
    fallback_cheap_model: str = "gpt-6.2-sol"

    anthropic_api_base: str = "https://api.anthropic.com"
    openai_api_base: str = "https://api.openai.com/v1"


settings = Settings()