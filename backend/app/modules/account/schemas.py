"""账号相关的请求 / 响应模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.account.models import IdentityType, Role, User
from app.modules.ticket.policy import mask_phone


class DepartmentBrief(BaseModel):
    id: int
    name: str


class UserOut(BaseModel):
    id: int
    staff_no: str
    name: str
    phone: str | None = Field(description="已脱敏")
    identity_type: IdentityType
    department: DepartmentBrief | None
    roles: list[Role]
    must_change_password: bool
    wechat_bound: bool

    @classmethod
    def of(cls, user: User) -> UserOut:
        dept = user.department
        return cls(
            id=user.id,
            staff_no=user.staff_no,
            name=user.name,
            phone=mask_phone(user.phone),
            identity_type=user.identity_type,
            department=DepartmentBrief(id=dept.id, name=dept.name) if dept else None,
            roles=sorted(user.role_set),
            must_change_password=user.must_change_password,
            wechat_bound=user.wx_openid is not None,
        )


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="有效期（秒）")
    user: UserOut


# ---------- 小程序 ----------


class MpLoginIn(BaseModel):
    code: str = Field(min_length=1, max_length=128, description="wx.login 返回的临时 code")


class MpLoginOut(BaseModel):
    bound: bool = Field(description="当前微信是否已绑定账号")
    # 已绑定时返回
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user: UserOut | None = None
    # 未绑定时返回：绑定页提交时带上
    bind_token: str | None = None


class MpBindIn(BaseModel):
    bind_token: str
    staff_no: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    new_password: str | None = Field(default=None, max_length=128, description="首次绑定必填")


# ---------- 公共 ----------


class AdminLoginIn(BaseModel):
    staff_no: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)
