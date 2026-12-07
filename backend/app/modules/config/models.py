"""基础配置：部门、楼栋楼层、隐患类型、系统参数。都由管理端维护，不在代码里写死。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.orm import IdMixin, TimestampMixin


class Department(IdMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(64), unique=True)
    # 责任部门可以被派单
    is_responsible: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 接收派单短信的手机号，1–3 个（校验在业务层）
    notify_phones: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}"
    )
    # 本部门处置人员可以查看"照片限定可见"类工单（如可疑人员）的照片，如保卫处
    can_view_restricted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Building(IdMixin, TimestampMixin, Base):
    __tablename__ = "buildings"

    name: Mapped[str] = mapped_column(String(64), unique=True)
    area: Mapped[str | None] = mapped_column(String(64))
    # 中心点（GCJ-02），用于小程序按距离排序楼栋；后续可补区域多边形
    center_lng: Mapped[float | None] = mapped_column(Numeric(10, 7, asdecimal=False))
    center_lat: Mapped[float | None] = mapped_column(Numeric(10, 7, asdecimal=False))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    floors: Mapped[list[Floor]] = relationship(
        back_populates="building", order_by="Floor.sort_order", cascade="all, delete-orphan"
    )


class Floor(IdMixin, Base):
    __tablename__ = "floors"
    __table_args__ = (UniqueConstraint("building_id", "name"),)

    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(32))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    building: Mapped[Building] = relationship(back_populates="floors")


class Category(IdMixin, TimestampMixin, Base):
    """隐患类型。特殊处理由标志位决定，代码里不按名称判断。"""

    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(32), unique=True)
    photo_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 紧急求助：小程序显示紧急电话，提交后立即短信通知调度员值班手机
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # 可疑人员：照片只对调度员和保卫处可见
    restricted_visibility: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    # 预留：自动派单的默认责任部门
    default_department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL")
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Setting(TimestampMixin, Base):
    """系统参数，键值对。短信模板也放这里，键为 sms_template.<事件>。"""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    description: Mapped[str | None] = mapped_column(Text)
