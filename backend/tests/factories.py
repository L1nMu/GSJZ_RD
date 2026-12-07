"""测试数据构造辅助函数。"""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.account.models import IdentityType, Role, User, UserRole
from app.modules.config.models import Building, Category, Department, Floor
from app.modules.files.models import StoredFile
from app.modules.report.models import Report
from app.modules.report.service import ReportInput, submit_report
from app.modules.ticket.models import Ticket, TicketStatus

_PASSWORD_HASH = hash_password("Test@123")


def make_user(session: Session, staff_no: str = "t001", roles=(Role.REPORTER,), **kw) -> User:
    user = User(
        staff_no=staff_no,
        name=kw.pop("name", f"用户{staff_no}"),
        identity_type=kw.pop("identity_type", IdentityType.STAFF),
        password_hash=_PASSWORD_HASH,
        roles=[UserRole(role=r) for r in roles],
        **kw,
    )
    session.add(user)
    session.flush()
    return user


def make_ticket(session: Session, ticket_no: str = "202612070001", **kw) -> Ticket:
    dept = Department(name=f"部门{ticket_no}", is_responsible=True)
    building = Building(name=f"楼{ticket_no}", floors=[Floor(name="1F")])
    category = Category(name=f"类{ticket_no}"[:32])
    session.add_all([dept, building, category])
    session.flush()
    ticket = Ticket(
        ticket_no=ticket_no,
        category_id=category.id,
        building_id=building.id,
        status=kw.pop("status", TicketStatus.REPORTED),
        **kw,
    )
    session.add(ticket)
    session.flush()
    return ticket


# ---------- 工单流程测试用的完整场景 ----------


def make_file(session: Session, uploader: User) -> uuid.UUID:
    f = StoredFile(
        storage_key=f"test/{uuid.uuid4()}.jpg",
        content_type="image/jpeg",
        size_bytes=1024,
        uploader_id=uploader.id,
    )
    session.add(f)
    session.flush()
    return f.id


@dataclass
class Campus:
    guard_dept: Department  # 保卫处
    logistics_dept: Department  # 后勤
    office_dept: Department  # 非责任部门
    hazard: Category  # 安全隐患：必须传照片
    help: Category  # 紧急求助：可不传照片
    building: Building
    other_building: Building
    reporter: User
    other_reporter: User
    dispatcher: User
    guard_a: User  # 保卫处处置员
    guard_b: User  # 保卫处处置员
    logistics: User  # 后勤处置员
    admin: User

    def submit(self, session: Session, reporter: User | None = None, **kw) -> Report:
        reporter = reporter or self.reporter
        data = ReportInput(
            category_id=kw.pop("category_id", self.help.id),
            description=kw.pop("description", "三楼走廊灭火器过期"),
            building_id=kw.pop("building_id", self.building.id),
            **kw,
        )
        return submit_report(session, reporter, data)


def make_campus(session: Session) -> Campus:
    guard = Department(name="保卫处", is_responsible=True, notify_phones=["13800000101"])
    logistics = Department(name="后勤管理处", is_responsible=True, notify_phones=["13800000201"])
    office = Department(name="信息中心", is_responsible=False)
    hazard = Category(name="安全隐患", photo_required=True, sort_order=1)
    help_ = Category(name="紧急求助", is_emergency=True, sort_order=4)
    building = Building(name="第一教学楼", floors=[Floor(name="1F"), Floor(name="2F")])
    other = Building(name="图书馆", floors=[Floor(name="1F")])
    session.add_all([guard, logistics, office, hazard, help_, building, other])
    session.flush()
    R, H = Role.REPORTER, Role.HANDLER

    def user(staff_no, roles=(R,), **kw):
        return make_user(session, staff_no, roles=roles, must_change_password=False, **kw)

    return Campus(
        guard_dept=guard,
        logistics_dept=logistics,
        office_dept=office,
        hazard=hazard,
        help=help_,
        building=building,
        other_building=other,
        reporter=user("s001"),
        other_reporter=user("s002"),
        dispatcher=user("d001", roles=[R, Role.DISPATCHER]),
        guard_a=user("g001", roles=[R, H], department_id=guard.id),
        guard_b=user("g002", roles=[R, H], department_id=guard.id),
        logistics=user("l001", roles=[R, H], department_id=logistics.id),
        admin=user("a001", roles=[R, Role.ADMIN]),
    )
