"""账号：用户和角色。学工号是用户唯一标识。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.orm import IdMixin, TimestampMixin, str_enum
from app.modules.config.models import Department


class IdentityType(StrEnum):
    STUDENT = "student"
    STAFF = "staff"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"  # 毕业、离职；不能登录，历史数据保留


class Role(StrEnum):
    REPORTER = "reporter"  # 上报人（所有账号默认具有）
    HANDLER = "handler"  # 处置人员，必须有所属部门
    DISPATCHER = "dispatcher"  # 调度员
    ADMIN = "admin"  # 系统管理员


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    staff_no: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    phone: Mapped[str | None] = mapped_column(String(20))
    identity_type: Mapped[IdentityType] = mapped_column(str_enum(IdentityType, 16))
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[UserStatus] = mapped_column(
        str_enum(UserStatus, 16), default=UserStatus.ACTIVE, server_default=UserStatus.ACTIVE
    )

    password_hash: Mapped[str] = mapped_column(String(255))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # 改密码、解绑时加 1，令旧的登录凭证失效
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # 登录失败 5 次锁定 15 分钟
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    wx_openid: Mapped[str | None] = mapped_column(String(64), unique=True)
    # 预留：统一身份认证的外部标识
    external_auth_id: Mapped[str | None] = mapped_column(String(128), unique=True)

    department: Mapped[Department | None] = relationship()
    roles: Mapped[list[UserRole]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def role_set(self) -> set[Role]:
        return {r.role for r in self.roles}


class UserRole(IdMixin, Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[Role] = mapped_column(str_enum(Role, 16))

    user: Mapped[User] = relationship(back_populates="roles")
