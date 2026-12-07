"""写操作日志。与业务操作同事务提交。"""

from typing import Any

from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog


class AuditAction:
    """操作类型常量（字符串，便于以后扩展）。"""

    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    BIND_WECHAT = "bind_wechat"
    UNBIND_WECHAT = "unbind_wechat"
    FORCE_UNBIND_WECHAT = "force_unbind_wechat"
    CHANGE_PASSWORD = "change_password"
    VIEW_ANONYMOUS_IDENTITY = "view_anonymous_identity"


def write_audit(
    session: Session,
    action: str,
    *,
    operator_id: int | None,
    target_type: str | None = None,
    target_id: int | str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditLog:
    log = AuditLog(
        operator_id=operator_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        detail=detail or {},
        ip=ip,
    )
    session.add(log)
    session.flush()
    return log
