"""进程内事件总线：事务内订阅者与提交后订阅者。"""

import logging
from dataclasses import dataclass

import pytest
from sqlalchemy import text

from app.core.events import EventBus


@dataclass(frozen=True)
class Ping:
    n: int


@dataclass(frozen=True)
class Other:
    pass


def test_in_tx_handler_receives_session_and_event(db):
    bus = EventBus()
    seen = []
    bus.subscribe(Ping, lambda s, e: seen.append((s, e)))
    bus.publish(db, Ping(1))
    bus.publish(db, Other())  # 没有订阅者
    assert seen == [(db, Ping(1))]


def test_in_tx_handler_error_propagates(db):
    bus = EventBus()

    def boom(_s, _e):
        raise RuntimeError("订阅者失败")

    bus.subscribe(Ping, boom)
    with pytest.raises(RuntimeError):
        bus.publish(db, Ping(1))


def test_subscribe_is_idempotent(db):
    bus = EventBus()
    seen = []

    def handler(_s, e):
        seen.append(e)

    bus.subscribe(Ping, handler)
    bus.subscribe(Ping, handler)
    bus.publish(db, Ping(1))
    assert seen == [Ping(1)]


def test_after_commit_runs_only_after_commit(db):
    bus = EventBus()
    seen = []
    bus.subscribe(Ping, seen.append, after_commit=True)
    db.execute(text("SELECT 1"))
    bus.publish(db, Ping(1))
    bus.publish(db, Ping(2))
    assert seen == []
    db.commit()
    assert seen == [Ping(1), Ping(2)]
    db.commit()  # 不会重复触发
    assert seen == [Ping(1), Ping(2)]


def test_after_commit_discarded_on_rollback(db):
    bus = EventBus()
    seen = []
    bus.subscribe(Ping, seen.append, after_commit=True)
    db.execute(text("SELECT 1"))
    bus.publish(db, Ping(1))
    db.rollback()
    db.commit()
    assert seen == []


def test_after_commit_error_is_logged_not_raised(db, caplog):
    bus = EventBus()
    seen = []

    def boom(_e):
        raise RuntimeError("外部系统不可用")

    bus.subscribe(Ping, boom, after_commit=True)
    bus.subscribe(Ping, seen.append, after_commit=True)
    db.execute(text("SELECT 1"))
    bus.publish(db, Ping(1))
    with caplog.at_level(logging.ERROR):
        db.commit()
    assert seen == [Ping(1)]  # 前一个失败不影响后一个
    assert "提交后事件处理失败" in caplog.text
