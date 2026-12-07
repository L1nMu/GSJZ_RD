"""数据可见范围、匿名显示、限定照片（设计文档 4.1 节）。"""

import pytest
from sqlalchemy import select

from app.modules.account.models import Role
from app.modules.ticket import service as ts
from app.modules.ticket.models import Ticket
from app.modules.ticket.policy import (
    ANONYMOUS_NAME,
    Viewpoint,
    can_view_photos,
    can_view_ticket,
    mask_phone,
    reporter_view,
    ticket_scope,
)
from tests.factories import make_user

V = Viewpoint


def visible(db, user, viewpoint) -> set[int]:
    return set(db.scalars(select(Ticket.id).where(ticket_scope(user, viewpoint))))


@pytest.fixture
def tickets(db, campus):
    """mine: 学生甲上报未派单；guard: 派给保卫处；logi: 派给后勤；others: 学生乙上报。"""
    mine = db.get(Ticket, campus.submit(db).ticket_id)
    guard = db.get(Ticket, campus.submit(db).ticket_id)
    logi = db.get(Ticket, campus.submit(db).ticket_id)
    others = db.get(Ticket, campus.submit(db, reporter=campus.other_reporter).ticket_id)
    ts.dispatch(db, guard, campus.dispatcher, department_id=campus.guard_dept.id)
    ts.dispatch(db, logi, campus.dispatcher, department_id=campus.logistics_dept.id)
    db.commit()
    return {"mine": mine.id, "guard": guard.id, "logi": logi.id, "others": others.id}


class TestScope:
    def test_reporter_sees_only_own(self, db, campus, tickets):
        assert visible(db, campus.reporter, V.REPORTER) == {
            tickets["mine"], tickets["guard"], tickets["logi"],
        }  # fmt: skip
        assert visible(db, campus.other_reporter, V.REPORTER) == {tickets["others"]}

    def test_handler_sees_department_tickets(self, db, campus, tickets):
        assert visible(db, campus.guard_a, V.HANDLER) == {tickets["guard"]}
        assert visible(db, campus.logistics, V.HANDLER) == {tickets["logi"]}

    def test_handler_keeps_tickets_they_handled_after_reassign(self, db, campus, tickets):
        t = db.get(Ticket, tickets["guard"])
        ts.accept(db, t, campus.guard_a)
        ts.resolve_ticket(db, t, campus.guard_a, note="done")
        db.commit()
        t.department_id = campus.logistics_dept.id  # 假设部门变更
        db.commit()
        assert tickets["guard"] in visible(db, campus.guard_a, V.HANDLER)
        assert tickets["guard"] not in visible(db, campus.guard_b, V.HANDLER)

    def test_admin_viewpoint_sees_all_for_dispatcher_and_admin(self, db, campus, tickets):
        assert visible(db, campus.dispatcher, V.ADMIN) == set(tickets.values())
        assert visible(db, campus.admin, V.ADMIN) == set(tickets.values())

    @pytest.mark.parametrize(
        ("who", "viewpoint"),
        [("reporter", V.ADMIN), ("reporter", V.HANDLER), ("guard_a", V.ADMIN),
         ("dispatcher", V.HANDLER)],
    )  # fmt: skip
    def test_wrong_viewpoint_sees_nothing(self, db, campus, tickets, who, viewpoint):
        assert visible(db, getattr(campus, who), viewpoint) == set()

    def test_can_view_ticket(self, db, campus, tickets):
        t = db.get(Ticket, tickets["logi"])
        assert can_view_ticket(db, campus.logistics, t, V.HANDLER)
        assert not can_view_ticket(db, campus.guard_a, t, V.HANDLER)


class TestAnonymity:
    @pytest.fixture
    def reports(self, db, campus):
        campus.reporter.phone = "13900000001"
        anon = campus.submit(db, is_anonymous=True)
        named = campus.submit(db)
        db.commit()
        return anon, named

    @pytest.mark.parametrize(
        ("viewer", "viewpoint"),
        [("guard_a", V.HANDLER), ("dispatcher", V.ADMIN), ("admin", V.ADMIN)],
    )
    def test_anonymous_hidden_from_everyone_else(self, campus, reports, viewer, viewpoint):
        anon, _ = reports
        view = reporter_view(anon, campus.reporter, getattr(campus, viewer), viewpoint)
        assert (view.name, view.phone, view.is_anonymous) == (ANONYMOUS_NAME, None, True)

    def test_reporter_sees_self(self, campus, reports):
        anon, _ = reports
        view = reporter_view(anon, campus.reporter, campus.reporter, V.REPORTER)
        assert (view.name, view.phone) == ("用户s001", "139****0001")

    def test_named_report(self, campus, reports):
        _, named = reports
        handler_view = reporter_view(named, campus.reporter, campus.guard_a, V.HANDLER)
        assert (handler_view.name, handler_view.phone) == ("用户s001", None)  # 处置人员看不到手机号
        admin_view = reporter_view(named, campus.reporter, campus.dispatcher, V.ADMIN)
        assert admin_view.phone == "139****0001"  # 调度员看到脱敏手机号


class TestRestrictedPhotos:
    @pytest.fixture
    def suspicious(self, db, campus):
        cat = campus.help
        cat.restricted_visibility = True
        campus.guard_dept.can_view_restricted = True
        t = db.get(Ticket, campus.submit(db).ticket_id)
        db.commit()
        return t

    def test_visibility(self, db, campus, suspicious):
        t = suspicious
        assert can_view_photos(db, campus.dispatcher, t, V.ADMIN)
        assert can_view_photos(db, campus.reporter, t, V.REPORTER)
        assert can_view_photos(db, campus.guard_a, t, V.HANDLER)  # 保卫处
        assert not can_view_photos(db, campus.logistics, t, V.HANDLER)  # 后勤
        assert not can_view_photos(db, campus.admin, t, V.ADMIN)  # 系统管理员不在范围内

    def test_normal_category_visible(self, db, campus):
        t = db.get(Ticket, campus.submit(db).ticket_id)
        assert can_view_photos(db, campus.logistics, t, V.HANDLER)


@pytest.mark.parametrize(
    ("phone", "masked"),
    [("13900000001", "139****0001"), (None, None), ("", None), ("12345", "*****")],
)
def test_mask_phone(phone, masked):
    assert mask_phone(phone) == masked


def test_roles_helper(db):
    u = make_user(db, "x1", roles=[Role.REPORTER, Role.HANDLER])
    assert u.role_set == {Role.REPORTER, Role.HANDLER}
