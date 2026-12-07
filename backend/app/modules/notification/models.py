"""通知：站内消息和短信发送记录。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.orm import CreatedAtMixin, IdMixin, TimestampMixin, str_enum


class Message(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_recipient_id_is_read", "recipient_id", "is_read"),)

    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(String(500))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SmsStatus(StrEnum):
    PENDING = "pending"  # 待发送 / 等待重试
    SENT = "sent"
    FAILED = "failed"  # 重试 3 次后仍失败


class SmsLog(IdMixin, TimestampMixin, Base):
    """每条短信一条记录。发送与业务解耦：失败不影响工单流转，由定时任务重试。"""

    __tablename__ = "sms_logs"
    __table_args__ = (Index("ix_sms_logs_status_next_retry_at", "status", "next_retry_at"),)

    phone: Mapped[str] = mapped_column(String(20))
    template: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(String(500))
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("ticket_events.id", ondelete="SET NULL")
    )
    status: Mapped[SmsStatus] = mapped_column(
        str_enum(SmsStatus, 16), default=SmsStatus.PENDING, server_default=SmsStatus.PENDING
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response: Mapped[str | None] = mapped_column(Text)
