from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Core
    database_url: str = "sqlite+aiosqlite:///./agent_team.db"
    knowledge_dir: Path = ROOT  # contains owner/, brand-os/, .claude/agents/
    secret_key: str = "change-me"
    owner_password: str = ""  # dashboard login; empty disables login (dev only)
    run_worker: bool = True

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        # Railway/Fly/Heroku hand out postgres:// or postgresql:// URLs
        for old in ("postgres://", "postgresql://"):
            if v.startswith(old):
                return "postgresql+asyncpg://" + v.removeprefix(old)
        return v

    # Safety. DRY_RUN=true means no external write ever happens.
    dry_run: bool = True
    auto_ship_routine: bool = True  # routine items that pass both gates ship without owner
    timezone: str = "UTC"

    # LLM
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-5-5"
    llm_max_tokens: int = 2000
    # Rough per-run cost estimate in cents counted against the budget gate
    llm_cost_cents_per_item: int = 2

    # Meta
    meta_page_id: str = ""
    meta_ig_user_id: str = ""
    meta_page_token: str = ""
    meta_app_secret: str = ""
    meta_verify_token: str = ""
    meta_graph_version: str = "v21.0"

    # Google
    google_client_id: str = ""
    google_client_secret: str = ""
    google_refresh_token: str = ""
    gsc_site_url: str = ""  # e.g. sc-domain:example.com
    gbp_account_id: str = ""
    gbp_location_id: str = ""

    # Metricool
    metricool_user_token: str = ""
    metricool_user_id: str = ""
    metricool_blog_id: str = ""

    # Thresholds
    spike_ratio: float = 1.5
    spike_min_clicks: int = 20
    rank_drop_positions: float = 3.0
    calendar_min_days_ahead: int = 14


@lru_cache
def get_settings() -> Settings:
    return Settings()
