"""登录凭证（JWT）。

audience 区分用途，小程序与管理端的凭证不能互用：
- mp：小程序登录凭证
- admin：管理端登录凭证
- mp-bind：小程序未绑定时的临时绑定凭证（携带 openid）
- file：照片签名链接（<image>/<img> 无法携带请求头，用短时签名代替）
凭证里的 ver 对应 User.token_version；改密码、解绑后版本号加 1，旧凭证随即失效。
"""

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Any

import jwt

from app.core import clock
from app.core.config import get_settings
from app.core.errors import UnauthorizedError

ALGORITHM = "HS256"


class Audience(StrEnum):
    MP = "mp"
    ADMIN = "admin"
    MP_BIND = "mp-bind"
    FILE = "file"


@dataclass(frozen=True)
class IssuedToken:
    token: str
    expires_in: int  # 秒


def _ttl(audience: Audience) -> timedelta:
    s = get_settings()
    return {
        Audience.MP: timedelta(days=s.mp_token_ttl_days),
        Audience.ADMIN: timedelta(hours=s.admin_token_ttl_hours),
        Audience.MP_BIND: timedelta(minutes=s.bind_token_ttl_minutes),
        Audience.FILE: timedelta(minutes=s.file_url_ttl_minutes),
    }[audience]


def encode(audience: Audience, claims: dict[str, Any]) -> IssuedToken:
    ttl = _ttl(audience)
    now = clock.now()
    payload = {**claims, "aud": audience.value, "iat": now, "exp": now + ttl}
    token = jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM)
    return IssuedToken(token=token, expires_in=int(ttl.total_seconds()))


def decode(token: str, audience: Audience) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            audience=audience.value,
            options={"require": ["exp", "aud"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("登录已过期，请重新登录", code="TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("登录凭证无效，请重新登录", code="TOKEN_INVALID") from exc


def issue_access_token(user_id: int, token_version: int, audience: Audience) -> IssuedToken:
    return encode(audience, {"sub": str(user_id), "ver": token_version})
