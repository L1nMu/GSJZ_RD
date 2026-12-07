"""两端登录接口共用的逻辑。"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.tokens import Audience, issue_access_token
from app.modules.account.models import User
from app.modules.account.schemas import TokenOut, UserOut
from app.modules.account.service import (
    AccountDisabledError,
    AccountLockedError,
    InvalidCredentialsError,
)
from app.modules.audit.service import AuditAction, write_audit


def run_password_auth[T](
    db: Session, fn: Callable[[], T], *, staff_no: str, channel: str, ip: str | None
) -> T:
    """执行含密码校验的操作。认证失败时先提交失败计数和审计日志，再抛出错误。"""
    try:
        return fn()
    except (InvalidCredentialsError, AccountLockedError, AccountDisabledError) as exc:
        write_audit(
            db,
            AuditAction.LOGIN_FAILED,
            operator_id=None,
            target_type="user",
            target_id=staff_no,
            detail={"channel": channel, "reason": exc.code},
            ip=ip,
        )
        db.commit()
        raise


def token_response(db: Session, user: User, audience: Audience, *, ip: str | None) -> TokenOut:
    """记录登录审计、提交事务并签发凭证。"""
    write_audit(
        db,
        AuditAction.LOGIN,
        operator_id=user.id,
        target_type="user",
        target_id=user.id,
        detail={"channel": audience.value},
        ip=ip,
    )
    db.commit()
    issued = issue_access_token(user.id, user.token_version, audience)
    return TokenOut(access_token=issued.token, expires_in=issued.expires_in, user=UserOut.of(user))
