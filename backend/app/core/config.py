"""应用配置：从环境变量和 backend/.env 读取。"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-insecure-jwt-secret-change-me-in-prod-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    # 同步驱动 psycopg 3
    database_url: str = "postgresql+psycopg://hazard:hazard@localhost:5432/hazard"
    # 输出 SQL 日志，便于本地调试
    database_echo: bool = False

    # 登录凭证（JWT，HS256）。生产环境必须设置为至少 32 字节的随机串
    jwt_secret: str = DEV_JWT_SECRET
    mp_token_ttl_days: int = 30  # 小程序登录有效期
    admin_token_ttl_hours: int = 8  # 管理端登录有效期
    bind_token_ttl_minutes: int = 10  # 小程序未绑定时的临时绑定凭证

    login_max_failures: int = 5  # 连续失败次数达到后锁定
    login_lock_minutes: int = 15

    # 微信 code 换 openid：mock 为模拟实现（开发 / 测试），real 调微信接口
    wechat_mode: Literal["mock", "real"] = "mock"
    wechat_appid: str = ""
    wechat_secret: str = ""

    # 照片等文件存储（本地磁盘，只由后端访问）。相对路径相对于启动目录
    storage_dir: str = "var/storage"
    max_upload_bytes: int = 2 * 1024 * 1024  # 小程序上传前已压缩到 ≤1MB，这里留余量
    file_url_ttl_minutes: int = 30  # 照片签名链接有效期

    # 短信：mock 为模拟实现（学校短信 API 文档到位前）
    sms_mode: Literal["mock"] = "mock"

    # 进程内定时任务（短信发送与重试、超时自动归档）。测试中关闭
    scheduler_enabled: bool = True

    @model_validator(mode="after")
    def _check_prod(self) -> Settings:
        if self.app_env == "prod":
            if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError("生产环境必须设置 JWT_SECRET（至少 32 字节随机串）")
            if self.wechat_mode != "real":
                raise ValueError("生产环境必须使用真实微信登录（WECHAT_MODE=real）")
        if self.wechat_mode == "real" and not (self.wechat_appid and self.wechat_secret):
            raise ValueError("WECHAT_MODE=real 时必须设置 WECHAT_APPID 和 WECHAT_SECRET")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
