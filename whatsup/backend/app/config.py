import os
from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # App
    app_name: str = "WhatsUp"
    environment: str = os.getenv("ENVIRONMENT", "development")
    debug: bool = os.getenv("DEBUG", "true").lower() == "true"

    # Database
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql+asyncpg://whatsup:whatsup_db_pass@localhost:5432/whatsup"
    )
    db_password: str = os.getenv("DB_PASSWORD", "whatsup_db_pass")

    # Redis
    redis_url: str = os.getenv("REDIS_URL", "redis://:redis_pass@localhost:6379/0")
    redis_password: str = os.getenv("REDIS_PASSWORD", "redis_pass")

    # Security
    fernet_key: str = os.getenv("FERNET_KEY", "")
    secret_key: str = os.getenv("SECRET_KEY", "change_me_in_production")

    # Meta WhatsApp
    meta_app_id: str = os.getenv("META_APP_ID", "")
    meta_app_secret: str = os.getenv("META_APP_SECRET", "")
    webhook_verify_token: str = os.getenv("WEBHOOK_VERIFY_TOKEN", "")
    meta_access_token: str = os.getenv("META_ACCESS_TOKEN", "")

    # LLM Services
    llm_api_url: str = os.getenv("LLM_API_URL", "http://localhost:8000")
    embed_api_url: str = os.getenv("EMBED_API_URL", "http://localhost:8001")
    embedding_dim: int = int(os.getenv("EMBEDDING_DIM", "1024"))

    # AI Configuration
    ai_confidence_threshold: float = float(os.getenv("AI_CONFIDENCE_THRESHOLD", "0.6"))
    rag_top_k: int = int(os.getenv("RAG_TOP_K", "5"))

    # Server
    uvicorn_host: str = os.getenv("UVICORN_HOST", "0.0.0.0")
    uvicorn_port: int = int(os.getenv("UVICORN_PORT", "8000"))

    # Logging
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # CORS
    cors_origins: list = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")

    # Frontend URLs
    frontend_api_url: str = os.getenv("VITE_API_URL", "http://localhost/api")
    frontend_ws_url: str = os.getenv("VITE_WS_URL", "ws://localhost/ws")

    # Deployment
    domain: str = os.getenv("DOMAIN", "localhost")
    letsencrypt_email: str = os.getenv("LETSENCRYPT_EMAIL", "admin@example.com")

    # Job Queue
    arq_workers: int = int(os.getenv("ARQ_WORKERS", "2"))
    arq_job_timeout: int = int(os.getenv("ARQ_JOB_TIMEOUT", "300"))
    arq_job_retries: int = int(os.getenv("ARQ_JOB_RETRIES", "3"))

    # Migrations
    auto_migrate: bool = os.getenv("AUTO_MIGRATE", "false").lower() == "true"

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()
