"""Application settings loaded from environment variables / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Sales & CRM Agent"
    environment: str = "development"

    # Database: PostgreSQL in production, SQLite fallback for quick local runs/tests
    database_url: str = f"sqlite:///{(BASE_DIR / 'crm.db').as_posix()}"

    # Auth
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 12

    # LLM provider: "anthropic" (Claude), "groq", "openai" (any OpenAI-compatible endpoint) or "none" (deterministic fallback)
    llm_provider: str = "groq"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.1
    llm_timeout_seconds: int = 30

    # Embeddings: "fastembed" (local ONNX model) or "hash" (dependency-free fallback)
    embedding_provider: str = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache_dir: str = str(BASE_DIR / ".model_cache")
    rag_chunk_size: int = 600
    rag_chunk_overlap: int = 100
    rag_top_k: int = 4
    rag_min_score: float = 0.55  # calibrated for bge-small cosine similarity

    # Files
    upload_dir: str = str(BASE_DIR / "uploads")
    max_upload_mb: int = 10

    # Rate limiting for AI endpoints (requests per window per user/IP)
    ai_rate_limit: int = 20
    ai_rate_window_seconds: int = 60

    # Email sending (optional). If SMTP host is empty, sends are simulated and logged.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "sales@verdanttech.example"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.llm_provider == "groq":
            return bool(self.groq_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key or self.openai_base_url)
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
