"""短信适配：学校现有短信 API。接口文档到位前使用模拟实现。"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SmsResult:
    ok: bool
    message: str = ""  # 网关返回信息，记入 SmsLog.response


class SmsSender(Protocol):
    def send(self, phone: str, content: str) -> SmsResult: ...


class MockSmsSender:
    """只记日志并保存在内存中，便于开发调试。"""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, phone: str, content: str) -> SmsResult:
        self.sent.append((phone, content))
        logger.info("[模拟短信] %s：%s", phone, content)
        return SmsResult(ok=True, message="mock")


@lru_cache
def get_sms_sender() -> SmsSender:
    mode = get_settings().sms_mode
    if mode == "mock":
        return MockSmsSender()
    raise NotImplementedError(f"未实现的短信模式：{mode}")
