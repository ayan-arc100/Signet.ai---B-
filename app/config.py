from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

_SERVER_DIR = Path(__file__).resolve().parents[1]
_ENV_FILE = _SERVER_DIR / ".env"
if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE)
load_dotenv()


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://signet:signet@localhost:5432/signet"
    REDIS_URL: str = "redis://localhost:6379/0"
    FRONTEND_URL: str = "http://localhost:3000"
    SESSION_SECRET: str = "development-secret-change-in-production-min-32-chars"

    STORAGE_BACKEND: str = "local"  # "local" | "s3"
    STORAGE_PATH: str = "./uploads"
    S3_BUCKET: str = ""
    S3_ENDPOINT: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""

    AI_PROVIDER: str = "stub"  # "stub" | "gemini" | "openai"
    GEMINI_API_KEY: str = ""
    GEMINI_API_KEY_2: str = ""
    OPENAI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    VIDEO_PROVIDER: str = "stub"  # "stub" | "magic_hour" | "heygen" | "d-id"
    VIDEO_API_KEY: str = ""
    MAGIC_HOUR_API_KEY: str = ""

    EMAIL_PROVIDER: str = "stub"  # "stub" | "smtp" | "sendgrid" | "resend"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_PASS: str = ""

    SENDGRID_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "Signet AI <onboarding@resend.dev>"


    DEBUG: bool = True

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
