from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Токен бота Telegram
    bot_token: str = Field(..., alias="BOT_TOKEN")

    # Настройки Docker-песочницы
    sandbox_image: str = Field(default="luabox-sandbox:latest", alias="SANDBOX_IMAGE")
    container_mem_limit: str = Field(default="64m", alias="CONTAINER_MEM_LIMIT")
    container_ttl_minutes: int = Field(default=15, alias="CONTAINER_TTL_MINUTES")
    cleanup_interval_seconds: int = Field(default=60, alias="CLEANUP_INTERVAL_SECONDS")

    # Таймаут ожидания ответа на команду Lua (секунды)
    exec_timeout_seconds: float = Field(default=10.0, alias="EXEC_TIMEOUT_SECONDS")


config = Settings()

