"""短信排队、模板渲染、发送与重试。"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.adapters.sms import MockSmsSender, SmsResult
from app.core import clock
from app.modules.config.models import Setting
from app.modules.notification.models import SmsLog, SmsStatus
from app.modules.notification.sms import (
    DEFAULT_TEMPLATES,
    MAX_RETRIES,
    process_pending,
    queue_sms,
    render,
)


class FlakySender:
    """按预设结果依次返回；结果为异常时抛出。"""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def send(self, phone, content):
        self.calls.append(phone)
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_render_default_and_override(db):
    params = {"ticket_no": "202612070001", "category": "安全隐患"}
    assert render(db, "dispatch", params) == DEFAULT_TEMPLATES["dispatch"].format(**params)
    db.add(Setting(key="sms_template.dispatch", value="工单{ticket_no}{unknown}"))
    db.flush()
    assert render(db, "dispatch", params) == "工单202612070001"  # 缺失参数留空
    with pytest.raises(KeyError):
        render(db, "nope", {})


def test_sms_contains_no_detail(db):
    content = render(db, "resolve", {"ticket_no": "1", "category": "安全隐患"})
    assert "请进入小程序查看" in content


@pytest.mark.parametrize("phone", [None, "", "123", "2380000000a", "138000000001"])
def test_queue_skips_invalid_phone(db, phone):
    assert queue_sms(db, phone, "dispatch", {}) is None
    assert db.scalars(select(SmsLog)).all() == []


def test_queue_and_send(db):
    log = queue_sms(db, " 13800000001 ", "redo", {"ticket_no": "X1"})
    db.commit()
    assert (log.phone, log.status) == ("13800000001", SmsStatus.PENDING)
    sender = MockSmsSender()
    assert process_pending(db, sender) == 1
    db.commit()
    assert log.status == SmsStatus.SENT and log.next_retry_at is None
    assert sender.sent == [("13800000001", log.content)]
    assert process_pending(db, sender) == 0  # 不会重复发送


def test_retry_with_increasing_delay_then_fail(db):
    log = queue_sms(db, "13800000001", "dispatch", {})
    db.commit()
    now = clock.now()
    sender = FlakySender(*[SmsResult(False, "busy")] * 3, RuntimeError("网关超时"))
    delays = []
    for _ in range(MAX_RETRIES + 1):
        assert process_pending(db, sender, now=now) == 1
        if log.next_retry_at:
            delays.append(log.next_retry_at - now)
            # 未到重试时间不发送
            assert process_pending(db, sender, now=log.next_retry_at - timedelta(seconds=1)) == 0
            now = log.next_retry_at
    assert delays == [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15)]
    assert (log.status, log.retry_count) == (SmsStatus.FAILED, 4)
    assert "网关超时" in log.response
    assert len(sender.calls) == 4  # 首次 + 重试 3 次


def test_retry_then_success(db):
    log = queue_sms(db, "13800000001", "dispatch", {})
    sender = FlakySender(SmsResult(False, "busy"), SmsResult(True, "ok"))
    now = clock.now()
    process_pending(db, sender, now=now)
    process_pending(db, sender, now=now + timedelta(minutes=1))
    assert (log.status, log.retry_count, log.response) == (SmsStatus.SENT, 1, "ok")
