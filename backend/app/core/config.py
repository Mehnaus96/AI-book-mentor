from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "BookMentor AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Security & Auth
    SECRET_KEY: str = "bookmentor-dev-secret-change-in-production-" + "9f8e7d6c5b4a3210"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days for local dev convenience

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Database (SQLite default; swap to postgresql+psycopg://... in production)
    DATABASE_URL: str = f"sqlite:///{(DATA_DIR / 'bookmentor.db').as_posix()}"

    # File storage
    UPLOAD_DIR: str = str(DATA_DIR / "uploads")
    SECURITY_UPLOAD_DIR: str = str(DATA_DIR / "security_uploads")
    MAX_UPLOAD_SIZE_MB: int = 30
    ALLOWED_EXTENSIONS: List[str] = [".pdf", ".epub", ".txt", ".md"]

    # Vector Storage (separate dirs for production library vs isolated security lab)
    CHROMA_DIR: str = str(DATA_DIR / "chroma")
    SECURITY_CHROMA_DIR: str = str(DATA_DIR / "security_chroma")

    # Default AI Providers (users can override per-account in Settings)
    DEFAULT_LLM_PROVIDER: str = "extractive"  # "openai" | "ollama" | "extractive"
    DEFAULT_LLM_BASE_URL: str = ""
    DEFAULT_LLM_MODEL: str = "gpt-4o-mini"
    OPENAI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    DEFAULT_EMBEDDING_PROVIDER: str = "local_hash"  # "local_hash" | "openai" | "ollama"
    DEFAULT_EMBEDDING_MODEL: str = "bookmentor-local-tfidf-384"

    # Rate Limiting (requests per minute per IP)
    RATE_LIMIT_PER_MINUTE: int = 120
    AUTH_RATE_LIMIT_PER_MINUTE: int = 30

    # Chunking defaults
    CHUNK_SIZE_WORDS: int = 320
    CHUNK_OVERLAP_WORDS: int = 60

    def ensure_directories(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        Path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.SECURITY_UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.CHROMA_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.SECURITY_CHROMA_DIR).mkdir(parents=True, exist_ok=True)


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    if s.APP_ENV == "production" and "dev-secret" in s.SECRET_KEY:
        s.SECRET_KEY = secrets.token_urlsafe(48)
    s.ensure_directories()
    return s


settings = get_settings()
