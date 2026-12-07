"""管理端接口 /api/admin/*：只在校内网访问，使用管理端独立的鉴权。

各业务模块的管理端路由在此汇总。
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/admin")
