"""管理端接口 /api/admin/*：只在校内网访问，使用管理端独立的鉴权。

各业务模块的管理端路由在此汇总。
"""

from fastapi import APIRouter

from app.modules.account.api_admin import router as account_router
from app.modules.files.api import admin_router as files_router
from app.modules.ticket.api_admin import router as ticket_router

router = APIRouter(prefix="/api/admin")
router.include_router(account_router)
router.include_router(ticket_router)
router.include_router(files_router)
