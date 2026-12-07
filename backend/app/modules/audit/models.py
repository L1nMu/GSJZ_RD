"""操作日志：只能查看，不能修改或删除（数据库触发器保证，见首次迁移）。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.orm import CreatedAtMixin, IdMixin


class AuditLog(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_operator_id_created_at", "operator_id", "created_at"),
        Index("ix_audit_logs_action_created_at", "action", "created_at"),
    )

    # 系统操作为空
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # 如 login、bind_wechat、ticket.dispatch、view_anonymous_identity、export
    action: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str | None] = mapped_column(String(32))
    target_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    ip: Mapped[str | None] = mapped_column(String(45))
