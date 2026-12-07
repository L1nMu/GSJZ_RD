"""示例数据初始化（仅限开发、测试环境）。

用法（在 backend/ 目录）：
    .venv/bin/python -m app.scripts.seed

可重复运行：按名称 / 学工号 / 键查找，已存在的记录不覆盖（保留管理员后来的修改），
只补齐缺失的记录、楼层和角色。示例账号密码取环境变量 SEED_PASSWORD，默认 Hazard@2026。
"""

import os
import sys
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.security import hash_password
from app.modules.account.models import IdentityType, Role, User, UserRole
from app.modules.config.models import Building, Category, Department, Floor, Setting

DEFAULT_SEED_PASSWORD = "Hazard@2026"

# (名称, 是否责任部门, 通知手机号, 可查看限定照片)
DEPARTMENTS: list[tuple[str, bool, list[str], bool]] = [
    ("保卫处", True, ["13800000101"], True),
    ("后勤管理处", True, ["13800000201", "13800000202"], False),
    ("宿舍管理中心", True, ["13800000301"], False),
    ("信息中心", False, [], False),
]

# (名称, 区域, 经度, 纬度, 楼层) —— 坐标为 GCJ-02 示例值
BUILDINGS: list[tuple[str, str, float, float, list[str]]] = [
    ("第一教学楼", "东区", 114.3651200, 30.5402100, ["1F", "2F", "3F", "4F", "5F"]),
    ("图书馆", "中区", 114.3622800, 30.5398600, ["B1", "1F", "2F", "3F", "4F", "5F", "6F"]),
    ("学生宿舍 1 号楼", "西区", 114.3589400, 30.5411300, ["1F", "2F", "3F", "4F", "5F", "6F"]),
    ("第一食堂", "中区", 114.3609100, 30.5387500, ["1F", "2F", "3F"]),
]

# (名称, 必须传照片, 紧急求助, 照片限定可见, 默认责任部门)
CATEGORIES: list[tuple[str, bool, bool, bool, str | None]] = [
    ("安全隐患", True, False, False, None),
    ("可疑人员", False, False, True, "保卫处"),
    ("设施损坏", True, False, False, "后勤管理处"),
    ("紧急求助", False, True, False, "保卫处"),
]

_SMS_SUFFIX = "请进入小程序查看。"
# 短信只写类型和工单号，不含隐患细节
SETTINGS: list[tuple[str, Any, str]] = [
    ("emergency_phone", "027-87000110", "保卫处紧急电话（小程序紧急求助页一键拨号）"),
    ("dispatcher_duty_phone", "13800000001", "调度员值班手机号（紧急求助短信）"),
    ("auto_archive_hours", 72, "待反馈超过该小时数未评价则自动归档"),
    (
        "sms_template.emergency_report",
        "【校园隐患】收到紧急求助工单（{ticket_no}），" + _SMS_SUFFIX,
        "短信模板：新上报（紧急求助）→ 调度员值班手机",
    ),
    (
        "sms_template.dispatch",
        "【校园隐患】您部门有新的{category}工单（{ticket_no}），" + _SMS_SUFFIX,
        "短信模板：派单 / 改派 → 责任部门通知手机号",
    ),
    (
        "sms_template.reject",
        "【校园隐患】您上报的{category}工单（{ticket_no}）未予受理，" + _SMS_SUFFIX,
        "短信模板：驳回 → 上报人",
    ),
    (
        "sms_template.resolve",
        "【校园隐患】您上报的{category}工单（{ticket_no}）已处置完成，" + _SMS_SUFFIX,
        "短信模板：提交处置结果 → 上报人",
    ),
    (
        "sms_template.redo",
        "【校园隐患】工单（{ticket_no}）上报人申请重办，" + _SMS_SUFFIX,
        "短信模板：申请重办 → 接单的处置人员",
    ),
]

# (学工号, 姓名, 手机号, 身份, 部门, 额外角色)；所有账号都有上报人角色
USERS: list[tuple[str, str, str, IdentityType, str | None, list[Role]]] = [
    ("admin01", "系统管理员", "13800000901", IdentityType.STAFF, "信息中心", [Role.ADMIN]),
    ("dispatch01", "调度员甲", "13800000001", IdentityType.STAFF, "保卫处", [Role.DISPATCHER]),
    ("guard01", "保卫处处置员", "13800000102", IdentityType.STAFF, "保卫处", [Role.HANDLER]),
    ("logistics01", "后勤处置员", "13800000203", IdentityType.STAFF, "后勤管理处", [Role.HANDLER]),
    ("dorm01", "宿管处置员", "13800000302", IdentityType.STAFF, "宿舍管理中心", [Role.HANDLER]),
    ("2026000001", "学生甲", "13900000001", IdentityType.STUDENT, None, []),
    ("2026000002", "学生乙", "13900000002", IdentityType.STUDENT, None, []),
]


def _get_by(session: Session, model: type, **filters: Any) -> Any:
    return session.scalars(select(model).filter_by(**filters)).one_or_none()


def seed(session: Session, password: str = DEFAULT_SEED_PASSWORD) -> Counter[str]:
    """写入示例数据，返回本次新建的记录数（按类型）。调用方负责提交。"""
    created: Counter[str] = Counter()

    departments: dict[str, Department] = {}
    for name, responsible, phones, restricted in DEPARTMENTS:
        dept = _get_by(session, Department, name=name)
        if dept is None:
            dept = Department(
                name=name,
                is_responsible=responsible,
                notify_phones=phones,
                can_view_restricted=restricted,
            )
            session.add(dept)
            created["department"] += 1
        departments[name] = dept
    session.flush()

    for order, (name, area, lng, lat, floor_names) in enumerate(BUILDINGS):
        building = _get_by(session, Building, name=name)
        if building is None:
            building = Building(
                name=name, area=area, center_lng=lng, center_lat=lat, sort_order=order
            )
            session.add(building)
            created["building"] += 1
        existing = {f.name for f in building.floors}
        for idx, floor_name in enumerate(floor_names):
            if floor_name not in existing:
                building.floors.append(Floor(name=floor_name, sort_order=idx))
                created["floor"] += 1

    for order, (name, photo, emergency, restricted, dept_name) in enumerate(CATEGORIES):
        if _get_by(session, Category, name=name) is None:
            session.add(
                Category(
                    name=name,
                    photo_required=photo,
                    is_emergency=emergency,
                    restricted_visibility=restricted,
                    default_department_id=departments[dept_name].id if dept_name else None,
                    sort_order=order,
                )
            )
            created["category"] += 1

    for key, value, description in SETTINGS:
        if session.get(Setting, key) is None:
            session.add(Setting(key=key, value=value, description=description))
            created["setting"] += 1

    password_hash: str | None = None
    for staff_no, name, phone, identity, dept_name, extra_roles in USERS:
        user = _get_by(session, User, staff_no=staff_no)
        if user is None:
            password_hash = password_hash or hash_password(password)
            user = User(
                staff_no=staff_no,
                name=name,
                phone=phone,
                identity_type=identity,
                department=departments[dept_name] if dept_name else None,
                password_hash=password_hash,
                # 示例账号免去首次改密，方便本地调试
                must_change_password=False,
            )
            session.add(user)
            created["user"] += 1
        have = user.role_set
        for role in [Role.REPORTER, *extra_roles]:
            if role not in have:
                user.roles.append(UserRole(role=role))
                created["user_role"] += 1

    session.flush()
    return created


def main() -> int:
    settings = get_settings()
    if settings.app_env == "prod":
        print("拒绝执行：示例数据只能写入开发 / 测试环境（APP_ENV=prod）", file=sys.stderr)
        return 1
    password = os.environ.get("SEED_PASSWORD", DEFAULT_SEED_PASSWORD)
    with get_session_factory()() as session:
        created = seed(session, password)
        session.commit()
    summary = "，".join(f"{k} {v}" for k, v in sorted(created.items())) or "无（数据已齐全）"
    print(f"示例数据初始化完成。本次新建：{summary}")
    print(f"示例账号：{'、'.join(u[0] for u in USERS)}；密码：{password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
