"""照片上传与读取权限。"""

from datetime import timedelta

import pytest

from app.adapters.storage import get_storage
from app.core import clock
from app.core.tokens import Audience, issue_access_token
from app.modules.files.models import StoredFile
from app.modules.files.service import file_url
from app.modules.ticket import service as ts
from app.modules.ticket.models import Ticket

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 200


def mp(user):
    token = issue_access_token(user.id, user.token_version, Audience.MP).token
    return {"Authorization": f"Bearer {token}"}


def admin(user):
    token = issue_access_token(user.id, user.token_version, Audience.ADMIN).token
    return {"Authorization": f"Bearer {token}"}


def upload(client, user, data=JPEG, name="a.jpg", ctype="image/jpeg"):
    return client.post("/api/mp/files", headers=mp(user), files={"file": (name, data, ctype)})


class TestUpload:
    @pytest.mark.parametrize(
        ("data", "ctype"), [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")]
    )
    def test_upload_image(self, client, db, campus, data, ctype):
        resp = upload(client, campus.reporter, data=data, ctype="application/octet-stream")
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert (body["content_type"], body["size_bytes"]) == (ctype, len(data))
        record = db.get(StoredFile, body["id"])
        assert record.uploader_id == campus.reporter.id
        assert get_storage().get(record.storage_key) == data
        assert record.storage_key.startswith(f"{clock.local_today():%Y/%m/%d}/")

    def test_rejects_non_image_even_if_declared_jpeg(self, client, campus):
        resp = upload(client, campus.reporter, data=b"<script>alert(1)</script>")
        assert resp.status_code == 415
        assert resp.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    def test_rejects_too_large(self, client, campus):
        resp = upload(client, campus.reporter, data=JPEG + b"\x00" * (2 * 1024 * 1024))
        assert resp.status_code == 413

    def test_rejects_empty(self, client, campus):
        assert upload(client, campus.reporter, data=b"").json()["error"]["code"] == "EMPTY_FILE"

    def test_requires_login(self, client):
        resp = client.post("/api/mp/files", files={"file": ("a.jpg", JPEG, "image/jpeg")})
        assert resp.status_code == 401

    def test_admin_has_no_upload(self, client, campus):
        resp = client.post(
            "/api/admin/files", headers=admin(campus.dispatcher),
            files={"file": ("a.jpg", JPEG, "image/jpeg")},
        )  # fmt: skip
        assert resp.status_code in (404, 405)  # 管理端没有上传接口


@pytest.fixture
def photo_ticket(client, db, campus):
    """学生甲带照片上报，已派给保卫处。返回 (文件 id, 工单)。"""
    file_id = upload(client, campus.reporter).json()["id"]
    db.expire_all()
    report = campus.submit(db, category_id=campus.hazard.id, file_ids=[file_id])
    ticket = db.get(Ticket, report.ticket_id)
    ts.dispatch(db, ticket, campus.dispatcher, department_id=campus.guard_dept.id)
    db.commit()
    return file_id, ticket


class TestRead:
    def get(self, client, file_id, headers=None, channel="mp", **params):
        return client.get(f"/api/{channel}/files/{file_id}", headers=headers or {}, params=params)

    def test_uploader_can_read_before_submit(self, client, campus):
        file_id = upload(client, campus.reporter).json()["id"]
        resp = self.get(client, file_id, mp(campus.reporter))
        assert resp.status_code == 200
        assert resp.content == JPEG
        assert resp.headers["content-type"] == "image/jpeg"
        assert resp.headers["cache-control"].startswith("private")
        assert self.get(client, file_id, mp(campus.other_reporter)).status_code == 403

    def test_ticket_based_access(self, client, campus, photo_ticket):
        file_id, _ = photo_ticket
        assert self.get(client, file_id, mp(campus.guard_a)).status_code == 200  # 本部门处置人员
        assert self.get(client, file_id, mp(campus.logistics)).status_code == 403  # 其他部门
        assert self.get(client, file_id, mp(campus.other_reporter)).status_code == 403
        assert self.get(client, file_id, admin(campus.dispatcher), "admin").status_code == 200
        # 管理端凭证不能读小程序路由，反之亦然
        assert self.get(client, file_id, admin(campus.dispatcher)).status_code == 401
        assert self.get(client, file_id, mp(campus.reporter), "admin").status_code == 401

    def test_restricted_category_photos(self, client, db, campus, photo_ticket):
        file_id, _ = photo_ticket
        db.get(type(campus.hazard), campus.hazard.id).restricted_visibility = True
        db.commit()
        assert self.get(client, file_id, mp(campus.guard_a)).status_code == 403  # 保卫处未开开关
        campus_guard = db.get(type(campus.guard_dept), campus.guard_dept.id)
        campus_guard.can_view_restricted = True
        db.commit()
        assert self.get(client, file_id, mp(campus.guard_a)).status_code == 200
        assert self.get(client, file_id, admin(campus.admin), "admin").status_code == 403

    def test_signed_url(self, client, db, campus, photo_ticket):
        file_id, _ = photo_ticket
        file = db.get(StoredFile, file_id)
        url = file_url(db, campus.guard_a, file, "mp")
        assert client.get(url).status_code == 200  # 无需请求头
        # 签名只对本文件、本渠道有效
        other_id = upload(client, campus.reporter, data=PNG).json()["id"]
        sig = url.split("sig=")[1]
        assert self.get(client, other_id, sig=sig).status_code == 401
        assert self.get(client, file_id, channel="admin", sig=sig).status_code == 401
        # 无权限时不签发
        with pytest.raises(Exception, match="没有权限"):
            file_url(db, campus.logistics, file, "mp")

    def test_signed_url_expires(self, client, db, campus, photo_ticket, monkeypatch):
        file_id, _ = photo_ticket
        past = clock.now() - timedelta(minutes=31)
        monkeypatch.setattr(clock, "now", lambda: past)
        url = file_url(db, campus.guard_a, db.get(StoredFile, file_id), "mp")
        monkeypatch.undo()
        assert client.get(url).status_code == 401

    def test_unknown_file(self, client, campus):
        missing = "00000000-0000-0000-0000-000000000000"
        assert self.get(client, missing, mp(campus.reporter)).status_code == 404
        assert self.get(client, "not-a-uuid", mp(campus.reporter)).status_code == 422
