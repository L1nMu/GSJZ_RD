"""小程序接口 /api/mp/*：经学校公网入口对外开放，使用小程序独立的鉴权。

不要把管理功能放到这里。各业务模块的小程序路由在此汇总。
"""

from fastapi import APIRouter

from app.modules.account.api_mp import router as account_router
from app.modules.files.api import mp_router as files_router

router = APIRouter(prefix="/api/mp")
router.include_router(account_router)
router.include_router(files_router)
