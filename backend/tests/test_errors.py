"""统一错误格式：所有错误都返回 {"error": {"code", "message", "details?"}}。"""

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    register_error_handlers,
)


class _Payload(BaseModel):
    count: int


@pytest.fixture
def err_client() -> TestClient:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/app-error")
    def app_error():
        raise AppError("类型不存在", code="CATEGORY_INVALID", details={"category_id": 9})

    @app.get("/not-found")
    def not_found():
        raise NotFoundError("工单不存在")

    @app.get("/http-error")
    def http_error():
        raise HTTPException(status_code=400, detail="缺少参数")

    @app.post("/validate")
    def validate(payload: _Payload):
        return payload

    @app.get("/boom")
    def boom():
        raise RuntimeError("内部细节 secret")

    return TestClient(app, raise_server_exceptions=False)


def test_app_error_with_details(err_client: TestClient):
    resp = err_client.get("/app-error")
    assert resp.status_code == 400
    assert resp.json()["error"] == {
        "code": "CATEGORY_INVALID",
        "message": "类型不存在",
        "details": {"category_id": 9},
    }


def test_app_error_subclass_defaults(err_client: TestClient):
    resp = err_client.get("/not-found")
    assert resp.status_code == 404
    assert resp.json() == {"error": {"code": "NOT_FOUND", "message": "工单不存在"}}


@pytest.mark.parametrize(
    ("exc_cls", "status", "code"),
    [
        (UnauthorizedError, 401, "UNAUTHORIZED"),
        (ForbiddenError, 403, "FORBIDDEN"),
        (ConflictError, 409, "CONFLICT"),
    ],
)
def test_error_subclasses(exc_cls, status, code):
    exc = exc_cls()
    assert (exc.status_code, exc.code) == (status, code)
    assert exc.message  # 有默认中文提示


def test_http_exception_keeps_custom_detail(err_client: TestClient):
    resp = err_client.get("/http-error")
    assert resp.status_code == 400
    assert resp.json() == {"error": {"code": "BAD_REQUEST", "message": "缺少参数"}}


def test_unknown_route_uses_chinese_message(err_client: TestClient):
    resp = err_client.get("/no-such-path")
    assert resp.status_code == 404
    assert resp.json() == {"error": {"code": "NOT_FOUND", "message": "资源不存在"}}


def test_method_not_allowed(err_client: TestClient):
    resp = err_client.post("/boom")
    assert resp.status_code == 405
    assert resp.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_validation_error(err_client: TestClient):
    resp = err_client.post("/validate", json={"count": "abc"})
    assert resp.status_code == 422
    body = resp.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "请求参数不正确"
    assert body["details"][0]["loc"] == ["body", "count"]


def test_unhandled_error_hides_internals(err_client: TestClient):
    resp = err_client.get("/boom")
    assert resp.status_code == 500
    assert resp.json()["error"] == {
        "code": "INTERNAL_ERROR",
        "message": "服务器内部错误，请稍后再试",
    }
    assert "secret" not in resp.text
