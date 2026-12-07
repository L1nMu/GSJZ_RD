"""数据模型的数据库约束。业务规则（状态机、权限）在后续步骤测试。"""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, StatementError
from sqlalchemy.orm.exc import StaleDataError

from app.core.db import get_session_factory
from app.modules.account.models import Role, User, UserRole, UserStatus
from app.modules.audit.models import AuditLog
from app.modules.ticket.models import Feedback, Ticket, TicketAction, TicketEvent, TicketStatus
from tests.factories import make_ticket, make_user


class TestUser:
    def test_defaults(self, db):
        user = make_user(db)
        db.commit()
        db.refresh(user)
        assert user.status == UserStatus.ACTIVE
        assert user.must_change_password is True
        assert user.token_version == 0
        assert user.role_set == {Role.REPORTER}

    def test_staff_no_unique(self, db):
        make_user(db, "dup")
        with pytest.raises(IntegrityError):
            make_user(db, "dup")

    def test_openid_unique_but_nullable(self, db):
        make_user(db, "a")
        make_user(db, "b")  # 两个未绑定微信的用户（openid 为空）可以共存
        make_user(db, "c", wx_openid="o-123")
        with pytest.raises(IntegrityError):
            make_user(db, "d", wx_openid="o-123")

    def test_role_unique_per_user(self, db):
        user = make_user(db)
        db.add(UserRole(user_id=user.id, role=Role.REPORTER))
        with pytest.raises(IntegrityError):
            db.flush()

    def test_enum_stored_as_value(self, db):
        make_user(db, "e1", roles=[Role.REPORTER, Role.HANDLER])
        db.commit()
        stored = db.execute(text("SELECT role FROM user_roles ORDER BY role")).scalars().all()
        assert stored == ["handler", "reporter"]

    def test_invalid_enum_rejected(self, db):
        user = make_user(db)
        user.status = "graduated"
        with pytest.raises(StatementError):
            db.flush()


class TestTicket:
    def test_ticket_no_unique(self, db):
        make_ticket(db, "202612070001")
        with pytest.raises(IntegrityError):
            db.add(
                Ticket(ticket_no="202612070001", category_id=1, building_id=1, status="reported")
            )
            db.flush()

    def test_event_payload_defaults(self, db):
        ticket = make_ticket(db)
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                action=TicketAction.SUBMIT,
                to_status=TicketStatus.REPORTED,
            )
        )
        db.commit()
        event = db.scalars(select(TicketEvent)).one()
        assert event.payload == {}
        assert event.actor_id is None
        assert event.from_status is None

    def test_optimistic_lock_on_concurrent_update(self, db):
        """两人同时接单：后提交者因版本号不一致失败（第 4 步映射为业务冲突错误）。"""
        ticket_id = make_ticket(db, status=TicketStatus.ACCEPTED).id
        db.commit()

        factory = get_session_factory()
        with factory() as s1, factory() as s2:
            t1 = s1.get(Ticket, ticket_id)
            t2 = s2.get(Ticket, ticket_id)
            t1.status = TicketStatus.PROCESSING
            s1.commit()
            t2.status = TicketStatus.PROCESSING
            with pytest.raises(StaleDataError):
                s2.commit()

        db.expire_all()
        assert db.get(Ticket, ticket_id).version == 2


class TestFeedback:
    @pytest.mark.parametrize("rating", [0, 6])
    def test_rating_range(self, db, rating):
        ticket = make_ticket(db)
        db.add(Feedback(ticket_id=ticket.id, rating=rating))
        with pytest.raises(IntegrityError):
            db.flush()

    def test_manual_feedback_requires_rating(self, db):
        ticket = make_ticket(db)
        db.add(Feedback(ticket_id=ticket.id, rating=None, is_auto=False))
        with pytest.raises(IntegrityError):
            db.flush()

    def test_auto_archive_without_rating_ok(self, db):
        ticket = make_ticket(db)
        db.add(Feedback(ticket_id=ticket.id, rating=None, is_auto=True))
        db.flush()

    def test_one_feedback_per_ticket(self, db):
        ticket = make_ticket(db)
        db.add(Feedback(ticket_id=ticket.id, rating=5))
        db.flush()
        db.add(Feedback(ticket_id=ticket.id, rating=4))
        with pytest.raises(IntegrityError):
            db.flush()


class TestAuditLog:
    def test_insert_allowed_update_delete_forbidden(self, db):
        db.add(AuditLog(action="login", detail={"ok": True}))
        db.commit()

        with pytest.raises(DBAPIError, match="操作日志不允许修改或删除"):
            db.execute(text("UPDATE audit_logs SET action = 'x'"))
        db.rollback()

        with pytest.raises(DBAPIError, match="操作日志不允许修改或删除"):
            db.execute(text("DELETE FROM audit_logs"))
        db.rollback()

        assert db.scalars(select(AuditLog.action)).all() == ["login"]


def test_user_department_relationship(db):
    from app.modules.config.models import Department

    dept = Department(name="保卫处", is_responsible=True, notify_phones=["13800000000"])
    db.add(dept)
    db.flush()
    user = make_user(db, "h1", roles=[Role.REPORTER, Role.HANDLER], department_id=dept.id)
    db.commit()
    db.expire_all()
    loaded = db.get(User, user.id)
    assert loaded.department.name == "保卫处"
    assert loaded.department.notify_phones == ["13800000000"]
