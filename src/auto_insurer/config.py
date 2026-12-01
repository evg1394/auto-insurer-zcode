from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment or .env."""

    app_name: str = "Auto Insurer CRM"
    database_url: str = "postgresql+psycopg://auto_insurer:change-me@127.0.0.1:5432/auto_insurer"
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    dadata_api_key: str | None = None
    dadata_enabled: bool = True
    secret_key: str | None = None
    secret_key_file: str = "data/secret.key"
    ocr_enabled: bool = True
    ocr_model_dir: str = "models/ocr"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="AUTO_INSURER_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
