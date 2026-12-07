"""工单的数据可见范围与匿名规则（设计文档 4.1 节）。

- 上报人：只看本人上报的工单。
- 处置人员：只看派给本部门的工单，以及本人接过的工单。
- 调度员、系统管理员（管理端）：全部工单。
- 匿名：对处置人员、调度员、系统管理员一律显示"匿名用户"、不显示手机号；
  管理员查看真实身份必须走专门接口（填原因、写审计日志）。
- 照片限定可见的类型（如可疑人员）：照片只对调度员、上报人本人、
  以及"可查看限定照片"部门（如保卫处）的处置人员可见。
"""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, false, or_, select
from sqlalchemy.orm import Session

from app.modules.account.models import Role, User
from app.modules.config.models import Category, Department
from app.modules.report.models import Report
from app.modules.ticket.models import Ticket

ANONYMOUS_NAME = "匿名用户"


class Viewpoint:
    """从哪个端、以什么身份查看。"""

    REPORTER = "reporter"  # 小程序 · 我的上报
    HANDLER = "handler"  # 小程序 · 处置工作台
    ADMIN = "admin"  # 管理端（调度员、系统管理员）


def ticket_scope(user: User, viewpoint: str) -> ColumnElement[bool]:
    """返回可用于 select(Ticket).where(...) 的过滤条件。"""
    roles = user.role_set
    if viewpoint == Viewpoint.ADMIN and roles & {Role.DISPATCHER, Role.ADMIN}:
        return Ticket.id.is_not(None)
    if viewpoint == Viewpoint.HANDLER and Role.HANDLER in roles:
        conds = [Ticket.handler_id == user.id]
        if user.department_id is not None:
            conds.append(Ticket.department_id == user.department_id)
        return or_(*conds)
    if viewpoint == Viewpoint.REPORTER:
        own = select(Report.ticket_id).where(Report.reporter_id == user.id)
        return Ticket.id.in_(own)
    return false()


def can_view_ticket(session: Session, user: User, ticket: Ticket, viewpoint: str) -> bool:
    stmt = select(Ticket.id).where(Ticket.id == ticket.id, ticket_scope(user, viewpoint))
    return session.scalar(stmt) is not None


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    if len(phone) < 7:
        return "*" * len(phone)
    return f"{phone[:3]}****{phone[-4:]}"


@dataclass(frozen=True)
class ReporterView:
    name: str
    phone: str | None  # 已脱敏；不可见时为 None
    is_anonymous: bool


def reporter_view(report: Report, reporter: User, viewer: User, viewpoint: str) -> ReporterView:
    """按查看者决定上报人如何显示。"""
    if viewer.id == reporter.id:
        return ReporterView(reporter.name, mask_phone(reporter.phone), report.is_anonymous)
    if report.is_anonymous:
        return ReporterView(ANONYMOUS_NAME, None, True)
    if viewpoint == Viewpoint.ADMIN:
        return ReporterView(reporter.name, mask_phone(reporter.phone), False)
    # 处置人员：显示姓名，不显示手机号
    return ReporterView(reporter.name, None, False)


def can_view_photos(session: Session, viewer: User, ticket: Ticket, viewpoint: str) -> bool:
    """在已能查看工单的前提下，能否查看其照片。"""
    category = session.get(Category, ticket.category_id)
    if category is None or not category.restricted_visibility:
        return True
    if viewpoint == Viewpoint.REPORTER:
        return True  # 本人上报的照片
    if viewpoint == Viewpoint.ADMIN:
        return Role.DISPATCHER in viewer.role_set
    if viewpoint == Viewpoint.HANDLER and viewer.department_id is not None:
        dept = session.get(Department, viewer.department_id)
        return bool(dept and dept.can_view_restricted)
    return False
