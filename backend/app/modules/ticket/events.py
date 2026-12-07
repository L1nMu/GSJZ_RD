"""工单对外发布的事件。通知、审计等模块订阅它，工单核心代码不依赖订阅者。"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.modules.ticket.models import TicketAction, TicketStatus


@dataclass(frozen=True)
class TicketChanged:
    """工单发生了一次操作（状态流转，或追加材料、修正类型等不改状态的操作）。

    每个 TicketChanged 对应一条 TicketEvent 记录。
    """

    ticket_id: int
    ticket_no: str
    event_id: int
    action: TicketAction
    from_status: TicketStatus | None
    to_status: TicketStatus
    actor_id: int | None
    category_id: int
    department_id: int | None
    handler_id: int | None
    occurred_at: datetime
    payload: dict[str, Any] = field(default_factory=dict)
