"""小程序登录：openid 绑定学工号、自动登录、解绑、凭证隔离。"""

import pytest
from sqlalchemy import select

from app.modules.account.models import Role, User, UserStatus
from app.modules.audit.models import AuditLog
from tests.factories import make_user

PW = "Test@123"  # factories 中的密码
NEW_PW = "NewPass2026"


def login(client, code="mock:dev-1"):
    return client.post("/api/mp/auth/login", json={"code": code})


def bind(client, bind_token, staff_no="s001", password=PW, new_password=NEW_PW):
    return client.post(
        "/api/mp/auth/bind",
        json={"bind_token": bind_token, "staff_no": staff_no, "password": password,
              "new_password": new_password},
    )  # fmt: skip


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def audit_actions(db):
    db.expire_all()
    return db.scalars(select(AuditLog.action).order_by(AuditLog.id)).all()


@pytest.fixture
def student(db):
    user = make_user(db, "s001", phone="13900000001")
    db.commit()
    return user


def bound_token(client, code="mock:dev-1") -> str:
    resp = bind(client, login(client, code).json()["bind_token"])
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_first_login_then_bind_then_auto_login(client, db, student):
    resp = login(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["bound"] is False and body["access_token"] is None and body["bind_token"]

    resp = bind(client, body["bind_token"])
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["user"]["staff_no"] == "s001"
    assert data["user"]["must_change_password"] is False  # 绑定时已改初始密码
    assert data["user"]["wechat_bound"] is True
    assert data["user"]["phone"] == "139****0001"
    assert data["expires_in"] == 30 * 24 * 3600

    # 再次进入小程序（新的 code，同一设备）自动登录
    again = login(client).json()
    assert again["bound"] is True and again["access_token"]
    me = client.get("/api/mp/me", headers=auth(again["access_token"]))
    assert me.status_code == 200 and me.json()["staff_no"] == "s001"
    assert audit_actions(db) == ["bind_wechat", "login", "login"]


def test_bind_requires_changing_initial_password(client, student):
    token = login(client).json()["bind_token"]
    resp = bind(client, token, new_password=None)
    assert resp.status_code == 400 and resp.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    resp = bind(client, token, new_password="12345678")
    assert resp.json()["error"]["code"] == "WEAK_PASSWORD"
    resp = bind(client, token, new_password=PW)  # 不能与原密码相同
    assert resp.json()["error"]["code"] == "WEAK_PASSWORD"


def test_bind_wrong_password_counts_failure(client, db, student):
    token = login(client).json()["bind_token"]
    resp = bind(client, token, password="wrong")
    assert resp.status_code == 401
    assert resp.json()["error"] == {"code": "INVALID_CREDENTIALS", "message": "学工号或密码错误"}
    db.expire_all()
    assert db.get(User, student.id).failed_login_count == 1
    assert audit_actions(db) == ["login_failed"]


def test_account_bound_to_another_wechat(client, student):
    bound_token(client, "mock:phone-a")
    other = login(client, "mock:phone-b").json()["bind_token"]
    resp = bind(client, other, password=NEW_PW, new_password=None)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "ACCOUNT_BOUND_ELSEWHERE"


def test_invalid_bind_token(client, student):
    resp = bind(client, "garbage")
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "TOKEN_INVALID"


def test_unbind_revokes_token(client, db, student):
    token = bound_token(client)
    assert client.post("/api/mp/auth/unbind", headers=auth(token)).status_code == 204
    resp = client.get("/api/mp/me", headers=auth(token))
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "TOKEN_REVOKED"
    assert login(client).json()["bound"] is False
    assert "unbind_wechat" in audit_actions(db)


def test_change_password_revokes_old_token(client, student):
    token = bound_token(client)
    resp = client.post(
        "/api/mp/auth/change-password", headers=auth(token),
        json={"old_password": NEW_PW, "new_password": "Another2026"},
    )  # fmt: skip
    assert resp.status_code == 200, resp.text
    assert client.get("/api/mp/me", headers=auth(token)).status_code == 401
    new = resp.json()["access_token"]
    assert client.get("/api/mp/me", headers=auth(new)).status_code == 200


def test_disabled_user_cannot_login_or_use_token(client, db, student):
    token = bound_token(client)
    student = db.get(User, student.id)
    student.status = UserStatus.DISABLED
    db.commit()
    assert login(client).json()["error"]["code"] == "ACCOUNT_DISABLED"
    resp = client.get("/api/mp/me", headers=auth(token))
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "ACCOUNT_DISABLED"


def test_mp_and_admin_tokens_are_isolated(client, db):
    make_user(db, "d001", roles=[Role.REPORTER, Role.DISPATCHER], must_change_password=False)
    db.commit()
    bind_tok = login(client, "mock:x").json()["bind_token"]
    mp_token = bind(client, bind_tok, staff_no="d001", new_password=None).json()["access_token"]
    admin_token = client.post(
        "/api/admin/auth/login", json={"staff_no": "d001", "password": PW}
    ).json()["access_token"]

    assert client.get("/api/mp/me", headers=auth(mp_token)).status_code == 200
    assert client.get("/api/admin/me", headers=auth(admin_token)).status_code == 200
    # 互不通用；绑定凭证也不能当登录凭证
    assert client.get("/api/admin/me", headers=auth(mp_token)).status_code == 401
    assert client.get("/api/mp/me", headers=auth(admin_token)).status_code == 401
    assert client.get("/api/mp/me", headers=auth(bind_tok)).status_code == 401


def test_me_exposes_roles_for_handler_entry(client, db):
    make_user(db, "h001", roles=[Role.REPORTER, Role.HANDLER], must_change_password=False)
    db.commit()
    bind_tok = login(client).json()["bind_token"]
    token = bind(client, bind_tok, staff_no="h001", new_password=None).json()["access_token"]
    assert client.get("/api/mp/me", headers=auth(token)).json()["roles"] == ["handler", "reporter"]


@pytest.mark.parametrize("header", [None, "Bearer", "Bearer x.y.z", "Basic abc"])
def test_missing_or_bad_token(client, header):
    headers = {"Authorization": header} if header else {}
    resp = client.get("/api/mp/me", headers=headers)
    assert resp.status_code == 401
