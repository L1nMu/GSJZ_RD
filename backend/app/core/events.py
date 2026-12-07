"""进程内事件分发。

两类订阅者：
- 事务内（默认）：handler(session, event)，与发布者处于同一事务，适合写站内消息、短信记录、
  审计日志等数据库记录。抛出异常会让整个操作失败并回滚。
- 提交后（after_commit=True）：handler(event)，事务成功提交后才调用，适合调用外部系统
  （如孪生推送）。异常只记日志，不影响已提交的业务。事务回滚则不会调用。

新增积分、超时预警、孪生推送等能力时，新增订阅者即可，不改工单核心代码。
"""

import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_PENDING_KEY = "pending_after_commit_events"

InTxHandler = Callable[[Session, Any], None]
AfterCommitHandler = Callable[[Any], None]


class EventBus:
    def __init__(self) -> None:
        self._in_tx: dict[type, list[InTxHandler]] = defaultdict(list)
        self._after_commit: dict[type, list[AfterCommitHandler]] = defaultdict(list)

    def subscribe(
        self, event_type: type, handler: Callable[..., None], *, after_commit: bool = False
    ) -> None:
        handlers = self._after_commit if after_commit else self._in_tx
        if handler not in handlers[event_type]:
            handlers[event_type].append(handler)

    def unsubscribe_all(self) -> None:
        self._in_tx.clear()
        self._after_commit.clear()

    def publish(self, session: Session, event: Any) -> None:
        for handler in list(self._in_tx[type(event)]):
            handler(session, event)
        if self._after_commit[type(event)]:
            session.info.setdefault(_PENDING_KEY, []).append((self, event))

    def _dispatch_after_commit(self, event: Any) -> None:
        for handler in list(self._after_commit[type(event)]):
            try:
                handler(event)
            except Exception:
                logger.exception("提交后事件处理失败：%s -> %r", type(event).__name__, handler)


@sa_event.listens_for(Session, "after_commit")
def _run_after_commit(session: Session) -> None:
    for bus, event in session.info.pop(_PENDING_KEY, []):
        bus._dispatch_after_commit(event)


@sa_event.listens_for(Session, "after_rollback")
def _discard_on_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)


# 应用全局的事件总线
bus = EventBus()
