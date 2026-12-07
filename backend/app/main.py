"""应用入口：uvicorn app.main:app"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, mp
from app.api.health import router as health_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.scheduler import build_scheduler

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.app_env == "prod" and settings.sms_mode == "mock":
        logger.warning("生产环境仍在使用模拟短信，短信不会真正发出（待学校短信 API 接入）")
    scheduler = build_scheduler() if settings.scheduler_enabled else None
    if scheduler:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="全员隐患上报与处置系统",
        version="0.1.0",
        lifespan=lifespan,
        # 生产环境不暴露接口文档
        docs_url=None if settings.app_env == "prod" else "/docs",
        redoc_url=None,
        openapi_url=None if settings.app_env == "prod" else "/openapi.json",
    )
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(mp.router)
    app.include_router(admin.router)
    return app


app = create_app()
