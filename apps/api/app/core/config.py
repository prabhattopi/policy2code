from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve both apps/api/.env and monorepo root .env so local dev is effortless
API_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = API_DIR.parents[1]


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables or .env."""

    app_name: str = "Policy2Code API"
    app_version: str = "0.1.0"
    app_env: str = "development"

    # Multi-Provider Free LLM Failover Chain
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"

    # Optional Integrations (used in later phases)
    github_token: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""

    # Runtime Guardrails
    cors_origins: str = "http://localhost:3000"
    max_clone_size_mb: int = 50
    audit_timeout_seconds: int = 120
    llm_timeout_seconds: float = 25.0

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(API_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @staticmethod
    def is_key_configured(value: str) -> bool:
        cleaned = (value or "").strip()
        return bool(cleaned) and not cleaned.startswith("your_")


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
