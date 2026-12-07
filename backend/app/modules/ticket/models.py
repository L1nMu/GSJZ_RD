"""工单：Ticket、TicketEvent、处置材料、评价、工单号流水。

工单状态只能经由状态机流转（第 4 步实现），每次流转写一条 TicketEvent。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.orm import CreatedAtMixin, IdMixin, TimestampMixin, str_enum


class TicketStatus(StrEnum):
    REPORTED = "reported"  # 已上报
    ACCEPTED = "accepted"  # 已受理（已派单）
    PROCESSING = "processing"  # 处置中
    PENDING_FEEDBACK = "pending_feedback"  # 待反馈
    ARCHIVED = "archived"  # 已归档
    REJECTED = "rejected"  # 已驳回
    WITHDRAWN = "withdrawn"  # 已撤回


class TicketAction(StrEnum):
    SUBMIT = "submit"  # 上报人提交
    DISPATCH = "dispatch"  # 调度员派单
    REJECT = "reject"  # 调度员驳回
    WITHDRAW = "withdraw"  # 上报人撤回
    ACCEPT = "accept"  # 处置人员接单
    RETURN = "return"  # 处置人员退回
    REASSIGN = "reassign"  # 调度员改派
    RESOLVE = "resolve"  # 处置人员提交处置结果
    RATE = "rate"  # 上报人评价
    REDO = "redo"  # 上报人申请重办
    AUTO_ARCHIVE = "auto_archive"  # 系统超时自动归档
    # 以下不改变状态，但同样记入时间轴
    SUPPLEMENT = "supplement"  # 上报人追加补充材料
    CHANGE_CATEGORY = "change_category"  # 调度员修正隐患类型


class RejectReason(StrEnum):
    FALSE_REPORT = "false_report"  # 误报
    DUPLICATE = "duplicate"  # 重复上报
    OUT_OF_SCOPE = "out_of_scope"  # 不属于受理范围
    OTHER = "other"


class Ticket(IdMixin, TimestampMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (Index("ix_tickets_status_created_at", "status", "created_at"),)

    # 年月日 + 4 位流水号，如 202611240001
    ticket_no: Mapped[str] = mapped_column(String(16), unique=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    status: Mapped[TicketStatus] = mapped_column(str_enum(TicketStatus, 24))
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    floor_id: Mapped[int | None] = mapped_column(ForeignKey("floors.id"))

    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    handler_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    handle_note: Mapped[str | None] = mapped_column(String(500))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 进入待反馈的截止时间，超过后自动归档
    feedback_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    is_redone: Mapped[bool] = mapped_column(default=False, server_default="false")

    reject_reason: Mapped[RejectReason | None] = mapped_column(str_enum(RejectReason, 24))
    reject_note: Mapped[str | None] = mapped_column(String(500))
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))

    # 预留：安全脑 AI 研判
    ai_label: Mapped[str | None] = mapped_column(String(64))
    ai_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4, asdecimal=False))
    review_label: Mapped[str | None] = mapped_column(String(64))

    # 乐观锁：并发更新（如两人同时接单）时后提交者失败
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012

    events: Mapped[list[TicketEvent]] = relationship(
        back_populates="ticket", order_by="TicketEvent.id", cascade="all, delete-orphan"
    )
    media: Mapped[list[TicketMedia]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )
    feedback: Mapped[Feedback | None] = relationship(back_populates="ticket")


class TicketEvent(IdMixin, CreatedAtMixin, Base):
    """工单事件：进度时间轴和审计的唯一数据来源，只追加不修改。"""

    __tablename__ = "ticket_events"
    __table_args__ = (Index("ix_ticket_events_ticket_id_id", "ticket_id", "id"),)

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    # 系统操作（自动归档）为空
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[TicketAction] = mapped_column(str_enum(TicketAction, 24))
    from_status: Mapped[TicketStatus | None] = mapped_column(str_enum(TicketStatus, 24))
    to_status: Mapped[TicketStatus | None] = mapped_column(str_enum(TicketStatus, 24))
    remark: Mapped[str | None] = mapped_column(Text)
    # 结构化附加信息，如派单的部门、驳回原因、重办前的评分
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")

    ticket: Mapped[Ticket] = relationship(back_populates="events")


class TicketMedia(IdMixin, CreatedAtMixin, Base):
    """处置后照片。重办后会有第二批，用 event_id 区分是哪次提交的。"""

    __tablename__ = "ticket_media"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("files.id"))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    ticket: Mapped[Ticket] = relationship(back_populates="media")


class Feedback(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "feedbacks"
    __table_args__ = (
        CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 5", name="rating_range"),
        # 自动归档没有评分；人工评价必须有评分
        CheckConstraint("is_auto OR rating IS NOT NULL", name="manual_has_rating"),
    )

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), unique=True
    )
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(500))
    is_auto: Mapped[bool] = mapped_column(default=False, server_default="false")

    ticket: Mapped[Ticket] = relationship(back_populates="feedback")


class TicketNoCounter(Base):
    """每日工单流水号计数，用 INSERT ... ON CONFLICT 原子递增。"""

    __tablename__ = "ticket_no_counters"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    last_seq: Mapped[int] = mapped_column(Integer)
