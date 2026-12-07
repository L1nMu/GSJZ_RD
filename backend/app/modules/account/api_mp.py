"""小程序账号接口：/api/mp/auth/*、/api/mp/me"""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.adapters.wechat import WeChatAuth, get_wechat_auth
from app.api.deps import client_ip, get_mp_user
from app.core.db import get_db
from app.core.errors import UnauthorizedError
from app.core.tokens import Audience, decode, encode
from app.modules.account import service
from app.modules.account.api_common import run_password_auth, token_response
from app.modules.account.models import User, UserStatus
from app.modules.account.schemas import (
    ChangePasswordIn,
    MpBindIn,
    MpLoginIn,
    MpLoginOut,
    TokenOut,
    UserOut,
)

router = APIRouter(tags=["小程序 · 账号"])


@router.post("/auth/login", response_model=MpLoginOut)
def login(
    body: MpLoginIn,
    request: Request,
    db: Session = Depends(get_db),
    wechat: WeChatAuth = Depends(get_wechat_auth),
) -> MpLoginOut:
    """用 wx.login 的 code 登录。已绑定直接返回登录凭证；未绑定返回绑定凭证。

    登录凭证过期后，小程序重新调用本接口即可自动续期。
    """
    openid = wechat.code_to_openid(body.code)
    user = service.find_by_openid(db, openid)
    if user is None:
        bind = encode(Audience.MP_BIND, {"openid": openid})
        return MpLoginOut(bound=False, bind_token=bind.token)
    if user.status != UserStatus.ACTIVE:
        raise service.AccountDisabledError()
    token = token_response(db, user, Audience.MP, ip=client_ip(request))
    return MpLoginOut(bound=True, **token.model_dump())


@router.post("/auth/bind", response_model=TokenOut)
def bind(body: MpBindIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    """首次使用：学工号 + 密码绑定当前微信；初始密码须同时修改。"""
    claims = decode(body.bind_token, Audience.MP_BIND)
    openid = claims.get("openid")
    if not openid:
        raise UnauthorizedError("绑定凭证无效，请重新进入小程序", code="TOKEN_INVALID")
    ip = client_ip(request)
    user = run_password_auth(
        db,
        lambda: service.bind_wechat(
            db,
            openid=openid,
            staff_no=body.staff_no,
            password=body.password,
            new_password=body.new_password,
            ip=ip,
        ),
        staff_no=body.staff_no,
        channel=Audience.MP.value,
        ip=ip,
    )
    return token_response(db, user, Audience.MP, ip=ip)


@router.post("/auth/unbind", status_code=status.HTTP_204_NO_CONTENT)
def unbind(
    request: Request, user: User = Depends(get_mp_user), db: Session = Depends(get_db)
) -> None:
    """解除当前微信与账号的绑定，当前登录随即失效。"""
    service.unbind_wechat(db, user, ip=client_ip(request))
    db.commit()


@router.post("/auth/change-password", response_model=TokenOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    user: User = Depends(get_mp_user),
    db: Session = Depends(get_db),
) -> TokenOut:
    """修改密码后旧凭证失效，返回新凭证。"""
    ip = client_ip(request)
    service.change_password(db, user, body.old_password, body.new_password, ip=ip)
    return token_response(db, user, Audience.MP, ip=ip)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_mp_user)) -> UserOut:
    """当前用户。"我的"页据 roles 是否含 handler 决定是否显示处置工作台入口。"""
    return UserOut.of(user)
