"""管理端工单接口（目前只有查看匿名上报人真实身份，其余在业务阶段实现）。"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_roles
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.account.models import Role, User
from app.modules.audit.service import AuditAction, write_audit
from app.modules.report.models import Report
from app.modules.ticket.policy import mask_phone
from app.modules.ticket.service import get_ticket

router = APIRouter(tags=["管理端 · 工单"])


class IdentityRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=200, description="查看原因，必填")


class ReporterIdentity(BaseModel):
    report_id: int
    is_anonymous: bool
    staff_no: str
    name: str
    phone: str | None


@router.post("/tickets/{ticket_id}/reporter-identity", response_model=list[ReporterIdentity])
def view_reporter_identity(
    ticket_id: int,
    body: IdentityRequest,
    request: Request,
    admin: User = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ReporterIdentity]:
    """系统管理员查看上报人真实身份。必须填写原因，并写入操作日志。"""
    reason = body.reason.strip()
    if not reason:
        raise AppError("请填写查看原因", code="INVALID_ARGUMENT")
    ticket = get_ticket(db, ticket_id)
    rows = db.execute(
        select(Report, User)
        .join(User, User.id == Report.reporter_id)
        .where(Report.ticket_id == ticket.id)
        .order_by(Report.id)
    ).all()
    write_audit(
        db,
        AuditAction.VIEW_ANONYMOUS_IDENTITY,
        operator_id=admin.id,
        target_type="ticket",
        target_id=ticket.id,
        detail={"ticket_no": ticket.ticket_no, "reason": reason},
        ip=client_ip(request),
    )
    db.commit()
    return [
        ReporterIdentity(
            report_id=r.id,
            is_anonymous=r.is_anonymous,
            staff_no=u.staff_no,
            name=u.name,
            phone=mask_phone(u.phone),
        )
        for r, u in rows
    ]
