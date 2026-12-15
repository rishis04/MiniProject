import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str | None) -> str:
    """Ensure PostgreSQL URLs use the psycopg 3 driver scheme."""
    if not raw_url:
        # Local SQLite fallback only when DATABASE_URL is not configured yet
        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(exist_ok=True)
        return f"sqlite:///{instance_dir / 'local_dev.db'}"
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key-change-in-env")
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # AI Chatbot (OpenAI-compatible provider; supports GEMMA_* or NVIDIA_* env vars)
    GEMMA_API_KEY = os.environ.get("GEMMA_API_KEY") or os.environ.get("NVIDIA_API_KEY", "")
    GEMMA_BASE_URL = os.environ.get("GEMMA_BASE_URL") or os.environ.get("NVIDIA_BASE_URL", "")
    GEMMA_MODEL = os.environ.get("GEMMA_MODEL") or os.environ.get("NVIDIA_MODEL", "google/gemma-4-26b-a4b")
    AI_APPROVAL_TTL_MINUTES = int(os.environ.get("AI_APPROVAL_TTL_MINUTES", "15"))


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
