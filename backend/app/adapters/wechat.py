"""微信登录适配：wx.login 的临时 code 换 openid。"""

import json
import logging
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


class WeChatLoginError(AppError):
    status_code = 400
    code = "WECHAT_LOGIN_FAILED"
    message = "微信登录失败，请重试"


class WeChatAuth(Protocol):
    def code_to_openid(self, code: str) -> str: ...


class MockWeChatAuth:
    """开发 / 测试用。

    开发者工具里每次 wx.login 的 code 都不同，为了让绑定能保持，约定：
    code 为 "mock:<标识>" 时 openid 固定为 "<标识>"；其他 code 得到 "mock-<code>"。
    """

    def code_to_openid(self, code: str) -> str:
        code = code.strip()
        if not code:
            raise WeChatLoginError()
        if code.startswith("mock:") and len(code) > len("mock:"):
            return code[len("mock:") :][:64]
        return f"mock-{code}"[:64]


class RealWeChatAuth:
    """调用微信 jscode2session 接口。"""

    URL = "https://api.weixin.qq.com/sns/jscode2session"

    def __init__(self, appid: str, secret: str, timeout: float = 5.0) -> None:
        self.appid = appid
        self.secret = secret
        self.timeout = timeout

    def code_to_openid(self, code: str) -> str:
        query = urllib.parse.urlencode(
            {
                "appid": self.appid,
                "secret": self.secret,
                "js_code": code,
                "grant_type": "authorization_code",
            }
        )
        try:
            with urllib.request.urlopen(f"{self.URL}?{query}", timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("调用微信 jscode2session 失败：%s", exc)
            raise WeChatLoginError() from exc
        openid = data.get("openid")
        if not openid:
            # 不记录 session_key 等敏感字段
            logger.warning("微信 jscode2session 返回错误：errcode=%s", data.get("errcode"))
            raise WeChatLoginError()
        return openid


@lru_cache
def get_wechat_auth() -> WeChatAuth:
    s = get_settings()
    if s.wechat_mode == "real":
        return RealWeChatAuth(s.wechat_appid, s.wechat_secret)
    return MockWeChatAuth()
