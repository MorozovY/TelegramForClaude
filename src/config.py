"""Application configuration."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # n8n webhook
    n8n_webhook_url: str = "https://n8n.ymorozov.ru/webhook/claude-events"
    n8n_webhook_secret: str = ""

    # Telegram authorization
    allowed_telegram_user_id: str = ""

    # Project paths
    project_base: str = "G:/projects"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # Resource limits (F9)
    max_concurrent_sessions: int = 5

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
