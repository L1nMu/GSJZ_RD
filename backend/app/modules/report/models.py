"""上报：一条上报属于一张工单，一张工单可以有多条上报（为去重聚合预留）。"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Float, ForeignKey, Numeric, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.orm import CreatedAtMixin, IdMixin, str_enum


class MediaType(StrEnum):
    IMAGE = "image"
    VIDEO = "video"  # 预留
    AUDIO = "audio"  # 预留


class Report(IdMixin, Base):
    __tablename__ = "reports"

    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # 匿名 = 对处置人和调度员匿名，系统内实名
    is_anonymous: Mapped[bool] = mapped_column(default=False, server_default="false")
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    description: Mapped[str] = mapped_column(String(200))
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"))
    floor_id: Mapped[int | None] = mapped_column(ForeignKey("floors.id"))
    location_note: Mapped[str | None] = mapped_column(String(50))
    # 定位可空（用户拒绝授权）；派单以楼栋楼层为准，坐标只作辅助
    longitude: Mapped[float | None] = mapped_column(Numeric(10, 7, asdecimal=False))
    latitude: Mapped[float | None] = mapped_column(Numeric(10, 7, asdecimal=False))
    coord_system: Mapped[str | None] = mapped_column(String(16))  # 小程序为 gcj02
    location_accuracy: Mapped[float | None] = mapped_column(Float)
    # 以服务器时间为准
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    media: Mapped[list[ReportMedia]] = relationship(
        back_populates="report", order_by="ReportMedia.sort_order", cascade="all, delete-orphan"
    )


class ReportMedia(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "report_media"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("files.id"))
    media_type: Mapped[MediaType] = mapped_column(
        str_enum(MediaType, 16), default=MediaType.IMAGE, server_default=MediaType.IMAGE
    )
    # 追加的材料单独显示在时间轴上，event_id 指向那次"追加"事件
    is_supplement: Mapped[bool] = mapped_column(default=False, server_default="false")
    event_id: Mapped[int | None] = mapped_column(ForeignKey("ticket_events.id"))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    report: Mapped[Report] = relationship(back_populates="media")
