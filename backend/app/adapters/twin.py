"""数字孪生平台（落图）适配。对方接口文档到位前不对接。

预留：作为 TicketChanged 的"提交后"订阅者推送工单位置和状态，失败不影响业务。
"""

import logging
from functools import lru_cache
from typing import Protocol

from app.modules.ticket.events import TicketChanged

logger = logging.getLogger(__name__)


class TwinPlatform(Protocol):
    def push_ticket(self, event: TicketChanged) -> None: ...


class LoggingTwinPlatform:
    """未对接时的实现：只记调试日志。"""

    def push_ticket(self, event: TicketChanged) -> None:
        logger.debug("[孪生预留] 工单 %s %s", event.ticket_no, event.action)


@lru_cache
def get_twin_platform() -> TwinPlatform:
    return LoggingTwinPlatform()
