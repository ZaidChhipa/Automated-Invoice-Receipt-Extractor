from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gemini_api_key: str | None = None
    auth_secret_key: str = ""
    auth_cookie_secure: bool = False
    database_url: str = "sqlite:///./invoices.db"
    upload_dir: Path = Path("./uploads")
    frontend_origin: str = "http://localhost:5173"
    max_upload_bytes: int = 10 * 1024 * 1024
    ollama_model: str = "qwen2.5:7b"
    ollama_timeout_seconds: int = 240
    # Optional OpenAI-compatible hosted model (e.g. Groq); when llm_api_key is set it replaces Ollama.
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_timeout_seconds: int = 30

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
