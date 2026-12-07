"""Alembic 迁移：可升级 / 回退，且与模型定义一致。"""

from alembic import command
from sqlalchemy import inspect

from app.core.db import get_engine
from app.models import Base
from tests.conftest import alembic_config


def _business_tables() -> set[str]:
    names = set(inspect(get_engine()).get_table_names())
    return names - {"alembic_version", "spatial_ref_sys"}


def test_models_match_migrations():
    # 模型有改动却没生成迁移时，这里会失败
    command.check(alembic_config())


def test_downgrade_to_base_and_upgrade_again():
    cfg = alembic_config()
    expected = {t.name for t in Base.metadata.sorted_tables}
    try:
        command.downgrade(cfg, "base")
        assert _business_tables() == set()
    finally:
        command.upgrade(cfg, "head")
    assert _business_tables() == expected
