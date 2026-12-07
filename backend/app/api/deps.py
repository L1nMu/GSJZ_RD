"""接口层公共依赖：鉴权与角色。

小程序（/api/mp）和管理端（/api/admin）的鉴权彼此独立：各自只接受本端的登录凭证。
"""

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.tokens import Audience, decode
from app.modules.account.models import Role, User, UserStatus
from app.modules.account.service import ADMIN_ROLES

bearer_scheme = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    # 部署时 uvicorn 以 --proxy-headers 运行，这里拿到的是 Nginx 转发的真实 IP
    return request.client.host if request.client else None


def authenticate_token(
    db: Session, creds: HTTPAuthorizationCredentials | None, audience: Audience
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise UnauthorizedError()
    claims = decode(creds.credentials, audience)
    try:
        user_id = int(claims["sub"])
        version = int(claims["ver"])
    except (KeyError, TypeError, ValueError) as exc:
        raise UnauthorizedError("登录凭证无效，请重新登录", code="TOKEN_INVALID") from exc
    user = db.get(User, user_id)
    if user is None or user.token_version != version:
        # 改密码、解绑后旧凭证失效
        raise UnauthorizedError("登录已失效，请重新登录", code="TOKEN_REVOKED")
    if user.status != UserStatus.ACTIVE:
        raise ForbiddenError("账号已停用", code="ACCOUNT_DISABLED")
    return user


def get_mp_user(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    return authenticate_token(db, creds, Audience.MP)


def get_admin_user(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    user = authenticate_token(db, creds, Audience.ADMIN)
    if not user.role_set & ADMIN_ROLES:
        raise ForbiddenError("没有管理端权限")
    return user


def _require_password_changed(user: User) -> User:
    if user.must_change_password:
        raise ForbiddenError("请先修改初始密码", code="PASSWORD_CHANGE_REQUIRED")
    return user


def mp_user(user: User = Depends(get_mp_user)) -> User:
    """小程序业务接口使用：已登录且已修改初始密码。"""
    return _require_password_changed(user)


def admin_user(user: User = Depends(get_admin_user)) -> User:
    """管理端业务接口使用：已登录且已修改初始密码。"""
    return _require_password_changed(user)


def require_roles(*roles: Role, base: Callable[..., User] = admin_user) -> Callable[..., User]:
    """要求具有任一指定角色。默认基于管理端鉴权；小程序接口传 base=mp_user。"""
    wanted = frozenset(roles)

    def dependency(user: User = Depends(base)) -> User:
        if not user.role_set & wanted:
            raise ForbiddenError()
        return user

    return dependency
