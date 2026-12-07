import pytest
from sqlalchemy import func, select

from app.core.security import verify_password
from app.modules.account.models import Role, User
from app.modules.config.models import Building, Category, Department, Setting
from app.scripts import seed as seed_module
from app.scripts.seed import seed


def test_seed_creates_sample_data(db):
    created = seed(db, password="Pw@12345")
    db.commit()

    assert created["department"] == len(seed_module.DEPARTMENTS)
    assert created["user"] == len(seed_module.USERS)
    assert db.scalar(select(func.count()).select_from(Building)) == len(seed_module.BUILDINGS)

    handler = db.scalars(select(User).filter_by(staff_no="guard01")).one()
    assert handler.role_set == {Role.REPORTER, Role.HANDLER}
    assert handler.department.name == "保卫处"
    assert verify_password("Pw@12345", handler.password_hash)

    emergency = db.scalars(select(Category).filter_by(is_emergency=True)).one()
    assert emergency.name == "紧急求助"
    assert db.get(Setting, "auto_archive_hours").value == 72


def test_seed_is_idempotent_and_keeps_admin_changes(db):
    seed(db)
    db.commit()
    dept = db.scalars(select(Department).filter_by(name="保卫处")).one()
    dept.notify_phones = ["13700000000"]  # 模拟管理员修改
    db.commit()

    again = seed(db)
    db.commit()

    assert sum(again.values()) == 0
    db.refresh(dept)
    assert dept.notify_phones == ["13700000000"]


def test_seed_refuses_prod(monkeypatch, capsys):
    from app.core.config import Settings

    monkeypatch.setattr(seed_module, "get_settings", lambda: Settings(app_env="prod"))
    assert seed_module.main() == 1
    assert "拒绝执行" in capsys.readouterr().err


@pytest.mark.parametrize("staff_no", [u[0] for u in seed_module.USERS])
def test_every_sample_user_is_reporter(db, staff_no):
    seed(db)
    db.flush()
    user = db.scalars(select(User).filter_by(staff_no=staff_no)).one()
    assert Role.REPORTER in user.role_set
