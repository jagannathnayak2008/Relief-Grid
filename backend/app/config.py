import os
from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ReliefGrid API"
    app_version: str = "0.1.0"
    environment: str = "development"
    port: int = 8000
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3-flash-preview"
    gemini_fallback_model: str = "gemini-2.5-flash-lite"
    gemini_thinking_budget: int = 0
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://localhost:5174,http://localhost:5175,https://relief-grid2.vercel.app"
    request_timeout_seconds: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        clean_frontend = self.frontend_url.strip().rstrip("/")
        if clean_frontend and clean_frontend not in origins:
            origins.append(clean_frontend)
        return origins

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    # Map GEMINI_API_KEY from backend/.env to GOOGLE_API_KEY for google-adk/google-genai
    # without ever hardcoding or logging secret values.
    if settings.gemini_api_key.strip() and not os.environ.get("GOOGLE_API_KEY"):
        os.environ["GOOGLE_API_KEY"] = settings.gemini_api_key.strip()
    return settings
