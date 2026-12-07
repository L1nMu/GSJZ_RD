"""测试公共配置：所有测试连接专用测试库 hazard_test，绝不连正式库。"""

import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://hazard:hazard@localhost:5432/hazard_test"

# 必须在导入 app 之前设置，确保配置读到的是测试库
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
os.environ["SCHEDULER_ENABLED"] = "false"
# 照片存储使用临时目录，测试结束后删除
_STORAGE_TMP = tempfile.mkdtemp(prefix="hazard-test-storage-")
os.environ["STORAGE_DIR"] = _STORAGE_TMP

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import get_engine, get_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


def prod_settings(**overrides):
    """满足生产环境校验的配置（测试"生产环境行为"时使用）。"""
    from app.core.config import Settings

    values = {
        "app_env": "prod",
        "jwt_secret": "p" * 48,
        "wechat_mode": "real",
        "wechat_appid": "wx-test",
        "wechat_secret": "secret",
    }
    return Settings(**{**values, **overrides})


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    cfg.attributes["configure_logger"] = False  # 不覆盖 pytest 的日志配置
    return cfg


@pytest.fixture(scope="session", autouse=True)
def _test_database() -> Iterator[None]:
    url = get_settings().database_url
    assert url.rsplit("/", 1)[-1].endswith("_test"), f"测试必须使用 *_test 库，当前：{url}"
    command.upgrade(alembic_config(), "head")
    yield
    shutil.rmtree(_STORAGE_TMP, ignore_errors=True)
    get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()


def truncate_all() -> None:
    """清空所有业务表。测试数据量小，逐表 DELETE 比 TRUNCATE 快得多；
    操作日志禁止 DELETE（触发器），有数据时才用 TRUNCATE。"""
    with get_engine().begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == "audit_logs":
                if conn.execute(text("SELECT EXISTS (SELECT 1 FROM audit_logs)")).scalar():
                    conn.execute(text("TRUNCATE audit_logs"))
            else:
                conn.execute(table.delete())


@pytest.fixture
def db() -> Iterator[Session]:
    """真实提交的会话；用例结束后清空所有业务表。"""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        truncate_all()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def campus(db: Session):
    from tests.factories import make_campus

    campus = make_campus(db)
    db.commit()
    return campus


@pytest.fixture
def published():
    """订阅全局事件总线，收集本用例发布的 TicketChanged；用例结束后清空订阅。"""
    from app.core.events import bus
    from app.modules.ticket.events import TicketChanged

    events: list[TicketChanged] = []
    bus.subscribe(TicketChanged, lambda _session, e: events.append(e))
    yield events
    bus.unsubscribe_all()
