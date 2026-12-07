"""应用配置：从环境变量和 backend/.env 读取。"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    # 同步驱动 psycopg 3
    database_url: str = "postgresql+psycopg://hazard:hazard@localhost:5432/hazard"
    # 输出 SQL 日志，便于本地调试
    database_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
