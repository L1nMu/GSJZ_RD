"""账号：认证、微信绑定 / 解绑、修改密码。

认证提供方做成可替换接口（A-5）：MVP 用本地学工号 + 密码；接入统一身份认证后新增实现即可。
函数只 flush 不 commit。注意：登录失败计数需要在抛错前提交，由接口层处理（见 api 模块）。
"""

import re
from datetime import timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import hash_password, needs_rehash, verify_password
from app.modules.account.models import Role, User, UserStatus
from app.modules.audit.service import AuditAction, write_audit

# 未知学工号时也做一次哈希校验，避免通过响应时间判断账号是否存在
_DUMMY_HASH = hash_password("dummy-password-for-timing")

ADMIN_ROLES = frozenset({Role.DISPATCHER, Role.ADMIN})


class InvalidCredentialsError(UnauthorizedError):
    code = "INVALID_CREDENTIALS"
    message = "学工号或密码错误"


class AccountLockedError(AppError):
    status_code = 423
    code = "ACCOUNT_LOCKED"
    message = "密码错误次数过多，账号已临时锁定，请稍后再试"


class AccountDisabledError(ForbiddenError):
    code = "ACCOUNT_DISABLED"
    message = "账号已停用"


class AuthProvider(Protocol):
    """认证提供方：验证身份，返回用户。失败时抛 AppError。"""

    def authenticate(self, session: Session, staff_no: str, password: str) -> User: ...


class LocalPasswordProvider:
    """本地学工号 + 密码认证，含失败锁定。

    失败时会先修改失败计数再抛错；调用方需要在捕获错误后提交事务，计数才能保存。
    """

    def authenticate(self, session: Session, staff_no: str, password: str) -> User:
        settings = get_settings()
        now = clock.now()
        user = session.scalars(
            select(User).where(User.staff_no == staff_no.strip()).with_for_update()
        ).one_or_none()
        if user is None:
            verify_password(password, _DUMMY_HASH)
            raise InvalidCredentialsError()
        if user.locked_until and user.locked_until > now:
            raise AccountLockedError(details={"locked_until": user.locked_until.isoformat()})
        if not verify_password(password, user.password_hash):
            user.failed_login_count += 1
            if user.failed_login_count >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_login_count = 0
            session.flush()
            raise InvalidCredentialsError()
        if user.status != UserStatus.ACTIVE:
            raise AccountDisabledError()
        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = now
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        session.flush()
        return user


def get_auth_provider() -> AuthProvider:
    return LocalPasswordProvider()


# ---------- 密码 ----------

_PASSWORD_RULE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,64}$")


def validate_new_password(new_password: str, old_password: str | None = None) -> None:
    if not _PASSWORD_RULE.match(new_password or ""):
        raise AppError("新密码须为 8–64 位，且同时包含字母和数字", code="WEAK_PASSWORD")
    if old_password is not None and new_password == old_password:
        raise AppError("新密码不能与原密码相同", code="WEAK_PASSWORD")


def set_password(session: Session, user: User, new_password: str) -> None:
    """设置新密码并使所有旧登录凭证失效。"""
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.token_version += 1
    session.flush()


def change_password(
    session: Session, user: User, old_password: str, new_password: str, *, ip: str | None
) -> None:
    if not verify_password(old_password, user.password_hash):
        raise AppError("原密码错误", code="WRONG_PASSWORD")
    validate_new_password(new_password, old_password)
    set_password(session, user, new_password)
    write_audit(
        session,
        AuditAction.CHANGE_PASSWORD,
        operator_id=user.id,
        target_type="user",
        target_id=user.id,
        ip=ip,
    )


# ---------- 微信绑定 ----------


def find_by_openid(session: Session, openid: str) -> User | None:
    return session.scalars(select(User).where(User.wx_openid == openid)).one_or_none()


def bind_wechat(
    session: Session,
    *,
    openid: str,
    staff_no: str,
    password: str,
    new_password: str | None,
    ip: str | None,
) -> User:
    """首次进入小程序：学工号 + 密码绑定当前微信。初始密码必须在绑定时修改。"""
    existing = find_by_openid(session, openid)
    if existing is not None:
        raise ConflictError("该微信已绑定账号，请直接登录", code="WECHAT_ALREADY_BOUND")
    user = get_auth_provider().authenticate(session, staff_no, password)
    if user.wx_openid and user.wx_openid != openid:
        raise ConflictError(
            "该账号已绑定其他微信，如需更换请先在原微信解绑或联系管理员",
            code="ACCOUNT_BOUND_ELSEWHERE",
        )
    if user.must_change_password:
        if not new_password:
            raise AppError("首次绑定需要修改初始密码", code="PASSWORD_CHANGE_REQUIRED")
        validate_new_password(new_password, password)
        set_password(session, user, new_password)
    user.wx_openid = openid
    session.flush()
    write_audit(
        session,
        AuditAction.BIND_WECHAT,
        operator_id=user.id,
        target_type="user",
        target_id=user.id,
        ip=ip,
    )
    return user


def unbind_wechat(
    session: Session, user: User, *, operator: User | None = None, ip: str | None
) -> None:
    """解除绑定。operator 为管理员时是强制解绑。原登录凭证随即失效。"""
    forced = operator is not None and operator.id != user.id
    if forced and Role.ADMIN not in operator.role_set:
        raise ForbiddenError()
    user.wx_openid = None
    user.token_version += 1
    session.flush()
    write_audit(
        session,
        AuditAction.FORCE_UNBIND_WECHAT if forced else AuditAction.UNBIND_WECHAT,
        operator_id=(operator or user).id,
        target_type="user",
        target_id=user.id,
        ip=ip,
    )
