"""管理端账号接口：/api/admin/auth/*、/api/admin/me、强制解绑。"""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_admin_user, require_roles
from app.core.db import get_db
from app.core.errors import ForbiddenError, NotFoundError
from app.core.tokens import Audience
from app.modules.account import service
from app.modules.account.api_common import run_password_auth, token_response
from app.modules.account.models import Role, User
from app.modules.account.schemas import AdminLoginIn, ChangePasswordIn, TokenOut, UserOut

router = APIRouter(tags=["管理端 · 账号"])


@router.post("/auth/login", response_model=TokenOut)
def login(body: AdminLoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    """学工号 + 密码登录。仅调度员、系统管理员可登录管理端。

    返回的 user.must_change_password 为 true 时，前端应跳转修改密码，其他接口会拒绝访问。
    """
    ip = client_ip(request)

    def authenticate() -> User:
        user = service.get_auth_provider().authenticate(db, body.staff_no, body.password)
        if not user.role_set & service.ADMIN_ROLES:
            raise ForbiddenError("没有管理端权限")
        return user

    user = run_password_auth(
        db, authenticate, staff_no=body.staff_no, channel=Audience.ADMIN.value, ip=ip
    )
    return token_response(db, user, Audience.ADMIN, ip=ip)


@router.post("/auth/change-password", response_model=TokenOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    user: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> TokenOut:
    ip = client_ip(request)
    service.change_password(db, user, body.old_password, body.new_password, ip=ip)
    return token_response(db, user, Audience.ADMIN, ip=ip)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_admin_user)) -> UserOut:
    return UserOut.of(user)


@router.post("/users/{user_id}/unbind-wechat", status_code=status.HTTP_204_NO_CONTENT)
def force_unbind_wechat(
    user_id: int,
    request: Request,
    operator: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    """系统管理员强制解除某账号的微信绑定（换手机、被他人绑定等）。"""
    target = db.get(User, user_id)
    if target is None:
        raise NotFoundError("用户不存在")
    service.unbind_wechat(db, target, operator=operator, ip=client_ip(request))
    db.commit()
