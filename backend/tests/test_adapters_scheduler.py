"""其他外部适配（模拟实现）与定时任务。"""

from datetime import timedelta

from sqlalchemy import select

from app.adapters import sms as sms_adapter
from app.adapters.safety_brain import get_safety_brain
from app.adapters.sms import MockSmsSender
from app.adapters.twin import get_twin_platform
from app.core import clock, scheduler
from app.modules.notification.models import SmsLog, SmsStatus
from app.modules.notification.sms import queue_sms
from app.modules.ticket import service as ts
from app.modules.ticket.events import TicketChanged
from app.modules.ticket.models import Ticket, TicketAction, TicketStatus


def test_safety_brain_noop():
    assert get_safety_brain().analyze(ticket_no="1", description="x", image_keys=[]) is None


def test_twin_push_does_not_raise():
    event = TicketChanged(
        ticket_id=1, ticket_no="1", event_id=1, action=TicketAction.SUBMIT, from_status=None,
        to_status=TicketStatus.REPORTED, actor_id=1, category_id=1, department_id=None,
        handler_id=None, occurred_at=clock.now(),
    )  # fmt: skip
    get_twin_platform().push_ticket(event)


def test_mock_sms_sender_records():
    sender = MockSmsSender()
    assert sender.send("13800000001", "hi").ok
    assert sender.sent == [("13800000001", "hi")]


def test_scheduler_jobs_registered():
    s = scheduler.build_scheduler()
    assert {j.id for j in s.get_jobs()} == {"send_sms", "auto_archive"}


def test_send_pending_sms_job(db, monkeypatch):
    sender = MockSmsSender()
    monkeypatch.setattr(scheduler, "get_sms_sender", lambda: sender)
    queue_sms(db, "13800000001", "dispatch", {"ticket_no": "1"})
    db.commit()
    assert scheduler.send_pending_sms_job() == 1
    db.expire_all()
    assert db.scalars(select(SmsLog.status)).one() == SmsStatus.SENT
    assert len(sender.sent) == 1


def test_auto_archive_job(db, campus):
    t = db.get(Ticket, campus.submit(db).ticket_id)
    ts.dispatch(db, t, campus.dispatcher, department_id=campus.guard_dept.id)
    ts.accept(db, t, campus.guard_a)
    ts.resolve_ticket(db, t, campus.guard_a, note="ok")
    t.feedback_due_at = clock.now() - timedelta(minutes=1)
    db.commit()
    assert scheduler.auto_archive_job() == 1
    db.expire_all()
    assert db.get(Ticket, t.id).status == TicketStatus.ARCHIVED


def test_default_sms_sender_is_mock():
    sms_adapter.get_sms_sender.cache_clear()
    assert isinstance(sms_adapter.get_sms_sender(), MockSmsSender)


def test_scheduler_follows_app_lifespan(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main
    from app.core.config import Settings

    calls = []

    class FakeScheduler:
        def start(self):
            calls.append("start")

        def shutdown(self, wait):
            calls.append("shutdown")

    monkeypatch.setattr(main, "build_scheduler", FakeScheduler)
    monkeypatch.setattr(main, "get_settings", lambda: Settings(scheduler_enabled=True))
    with TestClient(main.create_app()) as client:
        assert client.get("/openapi.json").status_code == 200
        assert calls == ["start"]
    assert calls == ["start", "shutdown"]

    calls.clear()
    monkeypatch.setattr(main, "get_settings", lambda: Settings(scheduler_enabled=False))
    with TestClient(main.create_app()):
        pass
    assert calls == []
