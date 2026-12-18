"""Environment-based configuration. Every value can be overridden through .env or the environment."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Margadarsi One"
    SCHOOL_NAME: str = "Margadarsi High School"
    ENV: str = "development"  # development | test | production

    # Database. PostgreSQL in production; SQLite works for quick local runs (PyCharm without Docker).
    DATABASE_URL: str = "sqlite:///./margadarsi.db"
    REDIS_URL: str = ""  # e.g. redis://localhost:6379/0  (empty = in-process cache)

    # Security
    SECRET_KEY: str = "change-me-in-.env-use-a-long-random-string"
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 7
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCK_MINUTES: int = 15
    RATE_LIMIT_PER_MINUTE: int = 600  # per IP; a whole school can share one Wi-Fi IP
    LOGIN_RATE_PER_IP: int = 60  # sign-in attempts per minute per IP (per-account limit is separate)
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Localisation
    TIMEZONE: str = "Asia/Kolkata"
    CURRENCY: str = "INR"
    DATE_FORMAT: str = "DD-MM-YYYY"

    # Storage
    STORAGE_DIR: str = "./storage"
    MAX_UPLOAD_MB: int = 10
    ALLOWED_UPLOAD_EXT: str = ".pdf,.jpg,.jpeg,.png,.webp,.doc,.docx,.xlsx,.csv,.mp4,.txt"

    # Integrations (left empty until real credentials exist — the app reports them as "not configured")
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMS_PROVIDER: str = ""  # e.g. msg91
    SMS_API_KEY: str = ""
    WHATSAPP_TOKEN: str = ""
    WHATSAPP_PHONE_ID: str = ""
    CREDENTIALS_KEY: str = ""  # seals school-issued first passwords so only the admin can read the login list
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # Transport / GPS
    GPS_APPROACH_METERS: int = 500
    GPS_ARRIVE_METERS: int = 80
    GPS_OFFLINE_SECONDS: int = 120
    GPS_RETENTION_DAYS: int = 90
    SCHOOL_LAT: float = 16.3990  # Bantumilli (approx.) — set the exact gate location in settings
    SCHOOL_LNG: float = 81.2780

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
