"""管理端登录、锁定、强制改密、强制解绑、查看匿名身份。"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core import clock
from app.modules.account.models import Role, User
from app.modules.audit.models import AuditLog
from tests.factories import make_user

PW = "Test@123"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def admin_login(client, staff_no, password=PW):
    return client.post("/api/admin/auth/login", json={"staff_no": staff_no, "password": password})


@pytest.fixture
def staff(db):
    R = Role.REPORTER
    users = {
        "dispatcher": make_user(db, "d001", roles=[R, Role.DISPATCHER], must_change_password=False),
        "admin": make_user(db, "a001", roles=[R, Role.ADMIN], must_change_password=False),
        "reporter": make_user(db, "s001", roles=[R], must_change_password=False),
        "newbie": make_user(db, "a002", roles=[R, Role.ADMIN]),  # 须修改初始密码
    }
    db.commit()
    return users


def token_of(client, staff_no):
    resp = admin_login(client, staff_no)
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_login_success(client, staff):
    resp = admin_login(client, "d001")
    assert resp.status_code == 200
    assert resp.json()["expires_in"] == 8 * 3600
    assert resp.json()["user"]["roles"] == ["dispatcher", "reporter"]


def test_reporter_cannot_login_admin(client, staff):
    resp = admin_login(client, "s001")
    assert resp.status_code == 403


def test_unknown_user_same_error_as_wrong_password(client, staff):
    a = admin_login(client, "nobody").json()
    b = admin_login(client, "d001", "wrong").json()
    assert a == b == {"error": {"code": "INVALID_CREDENTIALS", "message": "学工号或密码错误"}}


def test_lock_after_five_failures(client, db, staff, monkeypatch):
    for _ in range(5):
        assert admin_login(client, "d001", "wrong").status_code == 401
    resp = admin_login(client, "d001")  # 密码正确也被拒绝
    assert resp.status_code == 423 and resp.json()["error"]["code"] == "ACCOUNT_LOCKED"

    later = clock.now() + timedelta(minutes=16)
    monkeypatch.setattr(clock, "now", lambda: later)
    assert admin_login(client, "d001").status_code == 200
    db.expire_all()
    user = db.get(User, staff["dispatcher"].id)
    assert (user.failed_login_count, user.locked_until) == (0, None)


def test_success_resets_failure_count(client, db, staff):
    for _ in range(4):
        admin_login(client, "d001", "wrong")
    assert admin_login(client, "d001").status_code == 200
    for _ in range(4):
        admin_login(client, "d001", "wrong")
    assert admin_login(client, "d001").status_code == 200  # 未达 5 次，不锁定


def test_must_change_password_gate(client, staff):
    token = token_of(client, "a002")
    assert client.get("/api/admin/me", headers=auth(token)).json()["must_change_password"]
    resp = client.post(
        "/api/admin/tickets/1/reporter-identity", headers=auth(token), json={"reason": "x"}
    )
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    resp = client.post(
        "/api/admin/auth/change-password", headers=auth(token),
        json={"old_password": PW, "new_password": "Admin2026x"},
    )  # fmt: skip
    assert resp.status_code == 200
    new = resp.json()["access_token"]
    assert client.get("/api/admin/me", headers=auth(token)).status_code == 401  # 旧凭证失效
    resp = client.post(
        "/api/admin/tickets/999999/reporter-identity", headers=auth(new), json={"reason": "x"}
    )
    assert resp.status_code == 404  # 已通过门槛


def test_change_password_wrong_old(client, staff):
    token = token_of(client, "d001")
    resp = client.post(
        "/api/admin/auth/change-password", headers=auth(token),
        json={"old_password": "nope", "new_password": "Admin2026x"},
    )  # fmt: skip
    assert resp.json()["error"]["code"] == "WRONG_PASSWORD"


def test_force_unbind_wechat(client, db, staff):
    reporter = staff["reporter"]
    db.get(User, reporter.id).wx_openid = "o-1"
    db.commit()
    mp_token = client.post("/api/mp/auth/login", json={"code": "mock:o-1"}).json()["access_token"]

    url = f"/api/admin/users/{reporter.id}/unbind-wechat"
    assert client.post(url, headers=auth(token_of(client, "d001"))).status_code == 403
    assert client.post(url, headers=auth(token_of(client, "a001"))).status_code == 204

    db.expire_all()
    assert db.get(User, reporter.id).wx_openid is None
    assert client.get("/api/mp/me", headers=auth(mp_token)).status_code == 401
    log = db.scalars(select(AuditLog).filter_by(action="force_unbind_wechat")).one()
    assert (log.operator_id, log.target_id) == (staff["admin"].id, str(reporter.id))


class TestReporterIdentity:
    def test_admin_views_identity_with_audit(self, client, db, campus):
        report = campus.submit(db, is_anonymous=True)
        db.commit()
        campus.admin.must_change_password = False
        db.commit()
        url = f"/api/admin/tickets/{report.ticket_id}/reporter-identity"
        token = token_of(client, "a001")

        resp = client.post(url, headers=auth(token), json={"reason": "  "})
        assert resp.status_code == 400

        resp = client.post(url, headers=auth(token), json={"reason": "公安协查"})
        assert resp.status_code == 200
        assert resp.json() == [
            {"report_id": report.id, "is_anonymous": True, "staff_no": "s001",
             "name": "用户s001", "phone": None},
        ]  # fmt: skip
        log = db.scalars(select(AuditLog).filter_by(action="view_anonymous_identity")).one()
        assert log.operator_id == campus.admin.id
        assert log.detail["reason"] == "公安协查"

    def test_dispatcher_cannot_view_identity(self, client, db, campus):
        report = campus.submit(db, is_anonymous=True)
        campus.dispatcher.must_change_password = False
        db.commit()
        resp = client.post(
            f"/api/admin/tickets/{report.ticket_id}/reporter-identity",
            headers=auth(token_of(client, "d001")),
            json={"reason": "想看看"},
        )
        assert resp.status_code == 403
        assert db.scalars(select(AuditLog).filter_by(action="view_anonymous_identity")).all() == []
