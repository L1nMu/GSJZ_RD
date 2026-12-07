from fastapi.testclient import TestClient

from app.core.db import get_db
from app.main import create_app


def test_health_ok_when_database_reachable(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


class _BrokenSession:
    def execute(self, *_args, **_kwargs):
        raise ConnectionError("数据库连不上")


def test_health_503_when_database_down():
    app = create_app()
    app.dependency_overrides[get_db] = lambda: _BrokenSession()
    resp = TestClient(app).get("/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "database": "error"}
