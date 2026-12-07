"""工单服务：闭环主流程、各操作的权限 / 参数校验、并发与事件。"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core import clock
from app.core.errors import AppError, ForbiddenError
from app.core.events import bus
from app.modules.config.models import Setting
from app.modules.report.models import ReportMedia
from app.modules.ticket import service as ts
from app.modules.ticket.events import TicketChanged
from app.modules.ticket.models import (
    Feedback,
    RejectReason,
    Ticket,
    TicketAction,
    TicketEvent,
    TicketMedia,
    TicketStatus,
)
from app.modules.ticket.state_machine import IllegalTransitionError
from tests.factories import make_file

A, S = TicketAction, TicketStatus


def actions_of(db, ticket) -> list[tuple[A, S | None, S]]:
    rows = db.scalars(select(TicketEvent).filter_by(ticket_id=ticket.id).order_by(TicketEvent.id))
    return [(e.action, e.from_status, e.to_status) for e in rows]


def new_ticket(db, campus, **kw) -> Ticket:
    report = campus.submit(db, **kw)
    db.commit()
    return db.get(Ticket, report.ticket_id)


def dispatched(db, campus, dept=None) -> Ticket:
    t = new_ticket(db, campus)
    ts.dispatch(db, t, campus.dispatcher, department_id=(dept or campus.guard_dept).id)
    db.commit()
    return t


def processing(db, campus) -> Ticket:
    t = dispatched(db, campus)
    ts.accept(db, t, campus.guard_a)
    db.commit()
    return t


def pending_feedback(db, campus) -> Ticket:
    t = processing(db, campus)
    ts.resolve_ticket(db, t, campus.guard_a, note="已更换灭火器")
    db.commit()
    return t


# ---------- 闭环主流程 ----------


def test_full_closed_loop(db, campus, published):
    report = campus.submit(db)
    t = db.get(Ticket, report.ticket_id)
    ts.dispatch(db, t, campus.dispatcher, department_id=campus.guard_dept.id)
    ts.accept(db, t, campus.guard_a)
    ts.resolve_ticket(db, t, campus.guard_a, note="已处理")
    ts.rate(db, t, campus.reporter, rating=5, comment="很及时")
    db.commit()

    assert t.status == S.ARCHIVED
    assert t.handler_id == campus.guard_a.id
    assert actions_of(db, t) == [
        (A.SUBMIT, None, S.REPORTED),
        (A.DISPATCH, S.REPORTED, S.ACCEPTED),
        (A.ACCEPT, S.ACCEPTED, S.PROCESSING),
        (A.RESOLVE, S.PROCESSING, S.PENDING_FEEDBACK),
        (A.RATE, S.PENDING_FEEDBACK, S.ARCHIVED),
    ]
    fb = db.scalars(select(Feedback).filter_by(ticket_id=t.id)).one()
    assert (fb.rating, fb.comment, fb.is_auto) == (5, "很及时", False)
    assert t.feedback_due_at is None

    # 每条事件记录都发布了一次 TicketChanged，携带正确上下文
    assert [e.action for e in published] == [a for a, _, _ in actions_of(db, t)]
    dispatch_evt = published[1]
    assert dispatch_evt.ticket_no == t.ticket_no
    assert dispatch_evt.department_id == campus.guard_dept.id
    assert dispatch_evt.actor_id == campus.dispatcher.id
    assert dispatch_evt.payload == {"department_id": campus.guard_dept.id}


# ---------- 上报 / 工单号 ----------


class TestSubmit:
    def test_creates_ticket_report_and_media(self, db, campus):
        files = [make_file(db, campus.reporter) for _ in range(2)]
        floor = campus.building.floors[1]
        report = campus.submit(
            db, category_id=campus.hazard.id, file_ids=files, floor_id=floor.id,
            is_anonymous=True, longitude=114.36, latitude=30.54, coord_system="gcj02",
            location_accuracy=15.0, location_note="北侧楼梯口",
        )  # fmt: skip
        db.commit()
        t = db.get(Ticket, report.ticket_id)
        assert t.status == S.REPORTED
        assert (t.category_id, t.building_id, t.floor_id) == (
            campus.hazard.id, campus.building.id, floor.id,
        )  # fmt: skip
        assert report.is_anonymous
        assert report.coord_system == "gcj02"
        assert [m.file_id for m in report.media] == files
        assert actions_of(db, t) == [(A.SUBMIT, None, S.REPORTED)]

    def test_ticket_no_format_and_sequence(self, db, campus, monkeypatch):
        monkeypatch.setattr(clock, "local_today", lambda: date(2026, 11, 24))
        a = new_ticket(db, campus)
        b = new_ticket(db, campus, reporter=campus.other_reporter)
        assert (a.ticket_no, b.ticket_no) == ("202611240001", "202611240002")

    def test_ticket_no_restarts_each_day(self, db):
        assert ts.generate_ticket_no(db, date(2026, 1, 1)) == "202601010001"
        assert ts.generate_ticket_no(db, date(2026, 1, 1)) == "202601010002"
        assert ts.generate_ticket_no(db, date(2026, 1, 2)) == "202601020001"

    @pytest.mark.parametrize(
        ("kwargs", "code"),
        [
            ({"description": "  "}, "INVALID_ARGUMENT"),
            ({"description": "字" * 201}, "INVALID_ARGUMENT"),
            ({"location_note": "字" * 51}, "INVALID_ARGUMENT"),
            ({"category_id": 999999}, "INVALID_CATEGORY"),
            ({"building_id": 999999}, "INVALID_BUILDING"),
            ({"longitude": 114.3, "latitude": 30.5}, "INVALID_ARGUMENT"),  # 缺坐标系
            ({"longitude": 200.0, "latitude": 30.5, "coord_system": "gcj02"}, "INVALID_ARGUMENT"),
        ],
    )
    def test_validation(self, db, campus, kwargs, code):
        with pytest.raises(AppError) as exc_info:
            campus.submit(db, **kwargs)
        assert exc_info.value.code == code

    def test_floor_must_belong_to_building(self, db, campus):
        other_floor = campus.other_building.floors[0]
        with pytest.raises(AppError, match="楼层不属于所选楼栋"):
            campus.submit(db, floor_id=other_floor.id)

    def test_photo_required_category(self, db, campus):
        with pytest.raises(AppError) as exc_info:
            campus.submit(db, category_id=campus.hazard.id)
        assert exc_info.value.code == "PHOTO_REQUIRED"

    def test_cannot_use_others_file(self, db, campus):
        foreign = make_file(db, campus.other_reporter)
        with pytest.raises(AppError) as exc_info:
            campus.submit(db, file_ids=[foreign])
        assert exc_info.value.code == "INVALID_FILE"

    def test_malformed_file_id(self, db, campus):
        with pytest.raises(AppError) as exc_info:
            campus.submit(db, file_ids=["not-a-uuid"])
        assert exc_info.value.code == "INVALID_FILE"

    def test_at_most_nine_photos(self, db, campus):
        files = [make_file(db, campus.reporter) for _ in range(10)]
        with pytest.raises(AppError) as exc_info:
            campus.submit(db, file_ids=files)
        assert exc_info.value.code == "TOO_MANY_FILES"

    def test_rate_limit_three_per_minute(self, db, campus):
        for _ in range(3):
            campus.submit(db)
        with pytest.raises(AppError) as exc_info:
            campus.submit(db)
        assert (exc_info.value.code, exc_info.value.status_code) == ("TOO_MANY_REPORTS", 429)
        campus.submit(db, reporter=campus.other_reporter)  # 其他人不受影响


# ---------- 调度员 ----------


class TestDispatch:
    def test_requires_dispatcher(self, db, campus):
        t = new_ticket(db, campus)
        with pytest.raises(ForbiddenError):
            ts.dispatch(db, t, campus.guard_a, department_id=campus.guard_dept.id)

    @pytest.mark.parametrize("dept_attr", ["office_dept", None])
    def test_requires_responsible_department(self, db, campus, dept_attr):
        t = new_ticket(db, campus)
        dept_id = getattr(campus, dept_attr).id if dept_attr else 999999
        with pytest.raises(AppError) as exc_info:
            ts.dispatch(db, t, campus.dispatcher, department_id=dept_id)
        assert exc_info.value.code == "INVALID_DEPARTMENT"

    def test_dispatch_with_category_fix(self, db, campus):
        t = new_ticket(db, campus)
        ts.dispatch(
            db, t, campus.dispatcher, department_id=campus.guard_dept.id,
            category_id=campus.hazard.id,
        )  # fmt: skip
        db.commit()
        assert t.category_id == campus.hazard.id
        assert [a for a, _, _ in actions_of(db, t)] == [A.SUBMIT, A.CHANGE_CATEGORY, A.DISPATCH]

    def test_change_category_not_allowed_after_accept(self, db, campus):
        t = processing(db, campus)
        with pytest.raises(IllegalTransitionError):
            ts.change_category(db, t, campus.dispatcher, category_id=campus.hazard.id)

    def test_reassign(self, db, campus):
        t = dispatched(db, campus)
        with pytest.raises(AppError, match="不同的责任部门"):
            ts.reassign(db, t, campus.dispatcher, department_id=campus.guard_dept.id)
        ts.reassign(db, t, campus.dispatcher, department_id=campus.logistics_dept.id)
        db.commit()
        assert (t.status, t.department_id) == (S.ACCEPTED, campus.logistics_dept.id)
        # 原部门不能再接单，新部门可以
        with pytest.raises(ForbiddenError):
            ts.accept(db, t, campus.guard_a)
        ts.accept(db, t, campus.logistics)
        assert t.status == S.PROCESSING

    def test_reject_requires_note(self, db, campus):
        t = new_ticket(db, campus)
        with pytest.raises(AppError, match="驳回说明"):
            ts.reject(db, t, campus.dispatcher, reason=RejectReason.FALSE_REPORT, note=" ")

    def test_reject_duplicate_requires_existing_ticket(self, db, campus):
        first = new_ticket(db, campus)
        t = new_ticket(db, campus, reporter=campus.other_reporter)
        for bad in (None, "000000000000", t.ticket_no):
            with pytest.raises(AppError):
                ts.reject(
                    db, t, campus.dispatcher, reason=RejectReason.DUPLICATE, note="重复",
                    duplicate_of_no=bad,
                )  # fmt: skip
        ts.reject(
            db, t, campus.dispatcher, reason=RejectReason.DUPLICATE, note="重复",
            duplicate_of_no=first.ticket_no,
        )  # fmt: skip
        db.commit()
        assert (t.status, t.reject_reason, t.duplicate_of_id) == (
            S.REJECTED, RejectReason.DUPLICATE, first.id,
        )  # fmt: skip
        assert actions_of(db, t)[-1] == (A.REJECT, S.REPORTED, S.REJECTED)

    def test_archived_ticket_cannot_be_dispatched(self, db, campus):
        t = pending_feedback(db, campus)
        ts.rate(db, t, campus.reporter, rating=4)
        db.commit()
        with pytest.raises(IllegalTransitionError):
            ts.dispatch(db, t, campus.dispatcher, department_id=campus.guard_dept.id)


# ---------- 处置人员 ----------


class TestHandler:
    def test_only_department_handler_can_accept(self, db, campus):
        t = dispatched(db, campus)
        for outsider in (campus.logistics, campus.dispatcher, campus.reporter):
            with pytest.raises(ForbiddenError):
                ts.accept(db, t, outsider)

    def test_concurrent_accept_first_wins(self, db, campus):
        from app.core.db import get_session_factory

        ticket_id = dispatched(db, campus).id
        factory = get_session_factory()
        with factory() as s1, factory() as s2:
            t1, t2 = s1.get(Ticket, ticket_id), s2.get(Ticket, ticket_id)
            a, b = s1.merge(campus.guard_a), s2.merge(campus.guard_b)
            ts.accept(s1, t1, a)
            s1.commit()
            with pytest.raises(ts.TicketConflictError) as exc_info:
                ts.accept(s2, t2, b)
            assert exc_info.value.status_code == 409
        db.expire_all()
        t = db.get(Ticket, ticket_id)
        assert t.handler_id == campus.guard_a.id
        assert [a for a, _, _ in actions_of(db, t)].count(A.ACCEPT) == 1

    def test_return_goes_back_to_dispatcher(self, db, campus):
        t = dispatched(db, campus)
        with pytest.raises(AppError, match="退回原因"):
            ts.return_ticket(db, t, campus.guard_a, reason="")
        ts.return_ticket(db, t, campus.guard_a, reason="不属于本部门职责")
        db.commit()
        assert (t.status, t.department_id) == (S.REPORTED, None)
        assert actions_of(db, t)[-1] == (A.RETURN, S.ACCEPTED, S.REPORTED)
        # 可以重新派单
        ts.dispatch(db, t, campus.dispatcher, department_id=campus.logistics_dept.id)
        assert t.status == S.ACCEPTED

    def test_only_assigned_handler_can_resolve(self, db, campus):
        t = processing(db, campus)
        with pytest.raises(ForbiddenError):
            ts.resolve_ticket(db, t, campus.guard_b, note="x")

    def test_resolve_with_photos_and_due_time(self, db, campus, monkeypatch):
        db.add(Setting(key="auto_archive_hours", value=24))
        t = processing(db, campus)
        photos = [make_file(db, campus.guard_a) for _ in range(3)]
        with pytest.raises(AppError, match="处置说明"):
            ts.resolve_ticket(db, t, campus.guard_a, note="")
        event = ts.resolve_ticket(db, t, campus.guard_a, note="已修复", file_ids=photos)
        db.commit()
        assert t.status == S.PENDING_FEEDBACK
        assert t.handle_note == "已修复"
        assert t.feedback_due_at - t.handled_at == timedelta(hours=24)
        media = db.scalars(select(TicketMedia).filter_by(ticket_id=t.id)).all()
        assert [m.file_id for m in media] == photos
        assert {m.event_id for m in media} == {event.id}

    def test_resolve_photo_limit(self, db, campus):
        t = processing(db, campus)
        photos = [make_file(db, campus.guard_a) for _ in range(10)]
        with pytest.raises(AppError) as exc_info:
            ts.resolve_ticket(db, t, campus.guard_a, note="x", file_ids=photos)
        assert exc_info.value.code == "TOO_MANY_FILES"


# ---------- 上报人 ----------


class TestReporter:
    def test_withdraw_only_own_and_before_dispatch(self, db, campus):
        t = new_ticket(db, campus)
        with pytest.raises(ForbiddenError):
            ts.withdraw(db, t, campus.other_reporter)
        ts.withdraw(db, t, campus.reporter)
        assert t.status == S.WITHDRAWN

        t2 = dispatched(db, campus)
        with pytest.raises(IllegalTransitionError):
            ts.withdraw(db, t2, campus.reporter)

    def test_rate_validation(self, db, campus):
        t = pending_feedback(db, campus)
        with pytest.raises(ForbiddenError):
            ts.rate(db, t, campus.other_reporter, rating=5)
        for bad in (0, 6):
            with pytest.raises(AppError, match="1–5"):
                ts.rate(db, t, campus.reporter, rating=bad)

    def test_redo_once_only(self, db, campus):
        t = pending_feedback(db, campus)
        with pytest.raises(AppError, match="2 星及以下"):
            ts.redo(db, t, campus.reporter, rating=3, reason="没修好")
        with pytest.raises(AppError, match="重办原因"):
            ts.redo(db, t, campus.reporter, rating=1, reason="")
        ts.redo(db, t, campus.reporter, rating=1, reason="没修好")
        db.commit()
        assert (t.status, t.is_redone, t.handler_id) == (S.PROCESSING, True, campus.guard_a.id)
        assert t.feedback_due_at is None

        ts.resolve_ticket(db, t, campus.guard_a, note="重新处理")
        with pytest.raises(AppError) as exc_info:
            ts.redo(db, t, campus.reporter, rating=1, reason="还是没修好")
        assert exc_info.value.code == "REDO_LIMIT_REACHED"
        ts.rate(db, t, campus.reporter, rating=2)
        assert t.status == S.ARCHIVED

    def test_supplement(self, db, campus):
        t = new_ticket(db, campus, file_ids=[])
        with pytest.raises(AppError, match="补充说明或添加照片"):
            ts.supplement(db, t, campus.reporter)
        with pytest.raises(ForbiddenError):
            ts.supplement(db, t, campus.other_reporter, content="x")
        photos = [make_file(db, campus.reporter) for _ in range(2)]
        event = ts.supplement(db, t, campus.reporter, content="又发现一处", file_ids=photos)
        db.commit()
        assert t.status == S.REPORTED
        media = db.scalars(select(ReportMedia).filter_by(event_id=event.id)).all()
        assert all(m.is_supplement for m in media) and len(media) == 2
        assert actions_of(db, t)[-1] == (A.SUPPLEMENT, S.REPORTED, S.REPORTED)

    def test_supplement_total_photo_limit(self, db, campus):
        t = new_ticket(db, campus, file_ids=[make_file(db, campus.reporter) for _ in range(8)])
        two = [make_file(db, campus.reporter) for _ in range(2)]
        with pytest.raises(AppError) as exc_info:
            ts.supplement(db, t, campus.reporter, file_ids=two)
        assert exc_info.value.code == "TOO_MANY_FILES"
        ts.supplement(db, t, campus.reporter, file_ids=two[:1])

    def test_supplement_not_allowed_after_resolve(self, db, campus):
        t = pending_feedback(db, campus)
        with pytest.raises(IllegalTransitionError):
            ts.supplement(db, t, campus.reporter, content="x")


# ---------- 系统自动归档 ----------


def test_auto_archive_only_due_tickets(db, campus):
    due = pending_feedback(db, campus)
    not_due = pending_feedback(db, campus)
    not_due.feedback_due_at = clock.now() + timedelta(hours=1)
    due.feedback_due_at = clock.now() - timedelta(seconds=1)
    db.commit()

    assert ts.auto_archive_due(db) == 1
    db.commit()
    assert (due.status, not_due.status) == (S.ARCHIVED, S.PENDING_FEEDBACK)
    fb = db.scalars(select(Feedback).filter_by(ticket_id=due.id)).one()
    assert (fb.rating, fb.is_auto) == (None, True)
    last = db.scalars(
        select(TicketEvent).filter_by(ticket_id=due.id).order_by(TicketEvent.id.desc())
    ).first()
    assert (last.action, last.actor_id, last.remark) == (
        A.AUTO_ARCHIVE,
        None,
        ts.AUTO_ARCHIVE_REMARK,
    )
    assert ts.auto_archive_due(db) == 0


# ---------- 事件与事务 ----------


def test_subscriber_failure_rolls_back_transition(db, campus):
    """事务内订阅者失败 → 整个操作回滚，工单状态和事件记录都不变。"""
    t = new_ticket(db, campus)

    def boom(_session, _event):
        raise RuntimeError("通知写入失败")

    bus.subscribe(TicketChanged, boom)
    try:
        with pytest.raises(RuntimeError):
            ts.dispatch(db, t, campus.dispatcher, department_id=campus.guard_dept.id)
        db.rollback()
    finally:
        bus.unsubscribe_all()
    db.expire_all()
    assert db.get(Ticket, t.id).status == S.REPORTED
    assert [a for a, _, _ in actions_of(db, t)] == [A.SUBMIT]
