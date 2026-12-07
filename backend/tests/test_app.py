from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_docs_available_outside_prod(client: TestClient):
    assert client.get("/openapi.json").status_code == 200


def test_docs_hidden_in_prod(monkeypatch):
    monkeypatch.setattr("app.main.get_settings", lambda: Settings(app_env="prod"))
    prod = TestClient(create_app())
    assert prod.get("/docs").status_code == 404
    assert prod.get("/openapi.json").status_code == 404


def test_unknown_api_path_uses_unified_error(client: TestClient):
    for path in ("/api/mp/nope", "/api/admin/nope"):
        resp = client.get(path)
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"
