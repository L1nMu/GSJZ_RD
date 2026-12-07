"""应用入口：uvicorn app.main:app"""

from fastapi import FastAPI

from app.api import admin, mp
from app.api.health import router as health_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="全员隐患上报与处置系统",
        version="0.1.0",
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
