"""测试公共配置：所有测试连接专用测试库 hazard_test，绝不连正式库。"""

import os

DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://hazard:hazard@localhost:5432/hazard_test"

# 必须在导入 app 之前设置，确保配置读到的是测试库
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import get_engine, get_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _guard_test_database():
    url = get_settings().database_url
    assert url.rsplit("/", 1)[-1].endswith("_test"), f"测试必须使用 *_test 库，当前：{url}"
    yield
    get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
