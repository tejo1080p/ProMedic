"""All configuration comes from environment variables (or a local .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ProMedic+"
    app_env: str = "local"
    github_url: str = "https://github.com/tejo1080p/ProMedic"
    guide_url: str = "https://github.com/tejo1080p/ProMedic/blob/main/GUIDE.md"

    database_url: str = "sqlite:///./local.db"
    db_hostaddr: str | None = None  # local-only DNS workaround: IP passed to libpq, hostname still used for TLS

    groq_api_key: str | None = None
    gemini_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_fast_model: str = "openai/gpt-oss-20b"
    gemini_model: str = "gemini-3.5-flash"
    gemini_lite_model: str = "gemini-3.5-flash-lite"
    llm_timeout_s: int = 30
    llm_cache_enabled: bool = True

    # Uploads
    max_upload_mb: int = 5
    max_pdf_pages: int = 40
    min_blur_score: float = 60.0  # Laplacian variance below this = too blurry
    min_brightness: float = 70.0  # mean grey level below this = too dark

    storage_secret: str = "change-me-in-production"
    cors_origins: list[str] = []
    llm_rate_limit: str = "12/minute"


@lru_cache
def get_settings() -> Settings:
    return Settings()
