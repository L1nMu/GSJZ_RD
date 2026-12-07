"""测试数据构造辅助函数（直接写库，不经业务逻辑）。"""

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.account.models import IdentityType, Role, User, UserRole
from app.modules.config.models import Building, Category, Department, Floor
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
