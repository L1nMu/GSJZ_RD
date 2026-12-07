"""工单服务：所有状态变化的唯一入口。

每个操作：检查操作人权限和数据范围 → 经状态机确认流转合法 → 修改工单 →
写一条 TicketEvent → 发布 TicketChanged 事件。函数只 flush 不 commit，事务由调用方提交。
"""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core import clock
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.core.events import bus
from app.modules.account.models import Role, User
from app.modules.config.models import Building, Category, Department, Floor
from app.modules.config.service import auto_archive_hours
from app.modules.files.models import StoredFile
from app.modules.report.models import Report, ReportMedia
from app.modules.ticket.events import TicketChanged
from app.modules.ticket.models import (
    Feedback,
    RejectReason,
    Ticket,
    TicketAction,
    TicketEvent,
    TicketMedia,
    TicketStatus,
)
from app.modules.ticket.state_machine import INITIAL_STATUS, resolve

MAX_PHOTOS = 9
REDO_MAX_RATING = 2


class TicketConflictError(ConflictError):
    code = "TICKET_CONFLICT"
    message = "工单已被他人处理，请刷新后重试"


def invalid(message: str, code: str = "INVALID_ARGUMENT", **details: Any) -> AppError:
    return AppError(message, code=code, details=details or None)


# ---------- 工单号 ----------


def generate_ticket_no(session: Session, day=None) -> str:
    """年月日 + 4 位流水号（本地日期），并发安全。"""
    day = day or clock.local_today()
    seq = session.execute(
        text(
            "INSERT INTO ticket_no_counters (day, last_seq) VALUES (:day, 1) "
            "ON CONFLICT (day) DO UPDATE SET last_seq = ticket_no_counters.last_seq + 1 "
            "RETURNING last_seq"
        ),
        {"day": day},
    ).scalar_one()
    return f"{day:%Y%m%d}{seq:04d}"


# ---------- 内部工具 ----------


def _flush(session: Session) -> None:
    try:
        session.flush()
    except StaleDataError as exc:
        # 版本号不一致：工单在读取后被别人改过（如两人同时接单）
        raise TicketConflictError() from exc


def _record(
    session: Session,
    ticket: Ticket,
    action: TicketAction,
    actor: User | None,
    *,
    remark: str | None = None,
    payload: dict[str, Any] | None = None,
    from_status: TicketStatus | None = None,
    to_status: TicketStatus | None = None,
) -> TicketEvent:
    """经状态机流转（或记录不改状态的操作），写事件并发布。"""
    if action == TicketAction.SUBMIT:
        assert to_status is not None
    else:
        from_status = ticket.status
        to_status, _ = resolve(ticket.status, action)
        ticket.status = to_status

    event = TicketEvent(
        ticket_id=ticket.id,
        actor_id=actor.id if actor else None,
        action=action,
        from_status=from_status,
        to_status=to_status,
        remark=remark,
        payload=payload or {},
    )
    session.add(event)
    _flush(session)

    bus.publish(
        session,
        TicketChanged(
            ticket_id=ticket.id,
            ticket_no=ticket.ticket_no,
            event_id=event.id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            actor_id=event.actor_id,
            category_id=ticket.category_id,
            department_id=ticket.department_id,
            handler_id=ticket.handler_id,
            occurred_at=event.created_at,
            payload=dict(event.payload),
        ),
    )
    return event


def _require_state(ticket: Ticket, action: TicketAction) -> None:
    """先确认状态允许，再做权限和参数检查，让错误提示更准确。"""
    resolve(ticket.status, action)


def _require_role(actor: User, role: Role) -> None:
    if role not in actor.role_set:
        raise ForbiddenError()


def _require_department_handler(actor: User, ticket: Ticket) -> None:
    _require_role(actor, Role.HANDLER)
    if actor.department_id is None or actor.department_id != ticket.department_id:
        raise ForbiddenError("只能处理派给本部门的工单")


def _require_assigned_handler(actor: User, ticket: Ticket) -> None:
    _require_role(actor, Role.HANDLER)
    if ticket.handler_id != actor.id:
        raise ForbiddenError("只能处理本人已接单的工单")


def _require_reporter(session: Session, ticket: Ticket, actor: User) -> Report:
    report = session.scalars(
        select(Report)
        .where(Report.ticket_id == ticket.id, Report.reporter_id == actor.id)
        .order_by(Report.id)
        .limit(1)
    ).first()
    if report is None:
        raise ForbiddenError("只能操作本人上报的工单")
    return report


def _text(value: str | None, label: str, max_len: int, *, required: bool) -> str | None:
    value = (value or "").strip()
    if not value:
        if required:
            raise invalid(f"请填写{label}")
        return None
    if len(value) > max_len:
        raise invalid(f"{label}不能超过 {max_len} 字")
    return value


def _responsible_department(session: Session, department_id: int) -> Department:
    dept = session.get(Department, department_id)
    if dept is None or not dept.is_active or not dept.is_responsible:
        raise invalid("请选择有效的责任部门", code="INVALID_DEPARTMENT")
    return dept


def _active_category(session: Session, category_id: int) -> Category:
    category = session.get(Category, category_id)
    if category is None or not category.is_active:
        raise invalid("请选择有效的隐患类型", code="INVALID_CATEGORY")
    return category


def load_own_files(
    session: Session, actor: User, file_ids: Sequence[uuid.UUID | str], *, max_count: int
) -> list[StoredFile]:
    """校验文件存在且由本人上传，按传入顺序返回。"""
    try:
        file_ids = [i if isinstance(i, uuid.UUID) else uuid.UUID(str(i)) for i in file_ids]
    except ValueError as exc:
        raise invalid("照片标识无效", code="INVALID_FILE") from exc
    if len(set(file_ids)) != len(file_ids):
        raise invalid("照片重复", code="INVALID_FILE")
    if len(file_ids) > max_count:
        raise invalid(f"照片最多 {max_count} 张", code="TOO_MANY_FILES")
    if not file_ids:
        return []
    found = {
        f.id: f for f in session.scalars(select(StoredFile).where(StoredFile.id.in_(file_ids)))
    }
    if len(found) != len(file_ids) or any(f.uploader_id != actor.id for f in found.values()):
        raise invalid("照片不存在或未上传完成", code="INVALID_FILE")
    return [found[i] for i in file_ids]


# ---------- 创建 ----------


def create_ticket(
    session: Session, *, category: Category, building: Building, floor: Floor | None
) -> Ticket:
    """只建工单行；提交事件由 record_submitted 在上报和照片写入后记录。"""
    ticket = Ticket(
        ticket_no=generate_ticket_no(session),
        category_id=category.id,
        building_id=building.id,
        floor_id=floor.id if floor else None,
        status=INITIAL_STATUS,
    )
    session.add(ticket)
    _flush(session)
    return ticket


def record_submitted(session: Session, ticket: Ticket, reporter: User) -> TicketEvent:
    return _record(
        session, ticket, TicketAction.SUBMIT, reporter, to_status=INITIAL_STATUS, payload={}
    )


# ---------- 调度员 ----------


def change_category(session: Session, ticket: Ticket, actor: User, *, category_id: int) -> None:
    _require_role(actor, Role.DISPATCHER)
    _require_state(ticket, TicketAction.CHANGE_CATEGORY)
    category = _active_category(session, category_id)
    if category.id == ticket.category_id:
        raise invalid("隐患类型未变化")
    old = ticket.category_id
    ticket.category_id = category.id
    _record(
        session,
        ticket,
        TicketAction.CHANGE_CATEGORY,
        actor,
        payload={"from_category_id": old, "to_category_id": category.id},
    )


def dispatch(
    session: Session,
    ticket: Ticket,
    actor: User,
    *,
    department_id: int,
    category_id: int | None = None,
    remark: str | None = None,
) -> TicketEvent:
    """派单：必须选择责任部门，可同时修正隐患类型。"""
    _require_role(actor, Role.DISPATCHER)
    _require_state(ticket, TicketAction.DISPATCH)
    dept = _responsible_department(session, department_id)
    remark = _text(remark, "备注", 500, required=False)
    if category_id is not None and category_id != ticket.category_id:
        change_category(session, ticket, actor, category_id=category_id)
    ticket.department_id = dept.id
    return _record(
        session,
        ticket,
        TicketAction.DISPATCH,
        actor,
        remark=remark,
        payload={"department_id": dept.id},
    )


def reassign(
    session: Session, ticket: Ticket, actor: User, *, department_id: int, remark: str | None = None
) -> TicketEvent:
    _require_role(actor, Role.DISPATCHER)
    _require_state(ticket, TicketAction.REASSIGN)
    dept = _responsible_department(session, department_id)
    if dept.id == ticket.department_id:
        raise invalid("请选择不同的责任部门")
    remark = _text(remark, "备注", 500, required=False)
    old = ticket.department_id
    ticket.department_id = dept.id
    return _record(
        session,
        ticket,
        TicketAction.REASSIGN,
        actor,
        remark=remark,
        payload={"from_department_id": old, "department_id": dept.id},
    )


def reject(
    session: Session,
    ticket: Ticket,
    actor: User,
    *,
    reason: RejectReason,
    note: str,
    duplicate_of_no: str | None = None,
) -> TicketEvent:
    """驳回：必须选原因并填写说明；"重复上报"必须填关联工单号。"""
    _require_role(actor, Role.DISPATCHER)
    _require_state(ticket, TicketAction.REJECT)
    note = _text(note, "驳回说明", 500, required=True)
    duplicate: Ticket | None = None
    if reason == RejectReason.DUPLICATE:
        no = (duplicate_of_no or "").strip()
        if not no:
            raise invalid("重复上报请填写关联工单号")
        duplicate = session.scalars(select(Ticket).filter_by(ticket_no=no)).one_or_none()
        if duplicate is None or duplicate.id == ticket.id:
            raise invalid("关联工单号不存在", code="INVALID_DUPLICATE_TICKET")
    ticket.reject_reason = reason
    ticket.reject_note = note
    ticket.duplicate_of_id = duplicate.id if duplicate else None
    payload: dict[str, Any] = {"reason": reason.value}
    if duplicate:
        payload["duplicate_of_no"] = duplicate.ticket_no
    return _record(session, ticket, TicketAction.REJECT, actor, remark=note, payload=payload)


# ---------- 处置人员 ----------


def accept(session: Session, ticket: Ticket, actor: User) -> TicketEvent:
    """接单：本部门处置人员先到先得。并发时后提交者得到 TicketConflictError。"""
    _require_state(ticket, TicketAction.ACCEPT)
    _require_department_handler(actor, ticket)
    ticket.handler_id = actor.id
    return _record(session, ticket, TicketAction.ACCEPT, actor)


def return_ticket(session: Session, ticket: Ticket, actor: User, *, reason: str) -> TicketEvent:
    """退回调度员重新派单。"""
    _require_state(ticket, TicketAction.RETURN)
    _require_department_handler(actor, ticket)
    reason = _text(reason, "退回原因", 500, required=True)
    old = ticket.department_id
    ticket.department_id = None
    return _record(
        session,
        ticket,
        TicketAction.RETURN,
        actor,
        remark=reason,
        payload={"from_department_id": old},
    )


def resolve_ticket(
    session: Session,
    ticket: Ticket,
    actor: User,
    *,
    note: str,
    file_ids: Sequence[uuid.UUID] = (),
) -> TicketEvent:
    """提交处置结果：说明必填（≤500 字），处置后照片 0–9 张。"""
    _require_state(ticket, TicketAction.RESOLVE)
    _require_assigned_handler(actor, ticket)
    note = _text(note, "处置说明", 500, required=True)
    files = load_own_files(session, actor, file_ids, max_count=MAX_PHOTOS)
    now = clock.now()
    ticket.handle_note = note
    ticket.handled_at = now
    ticket.feedback_due_at = now + timedelta(hours=auto_archive_hours(session))
    event = _record(
        session,
        ticket,
        TicketAction.RESOLVE,
        actor,
        remark=note,
        payload={"photo_count": len(files)},
    )
    for order, f in enumerate(files):
        session.add(
            TicketMedia(ticket_id=ticket.id, file_id=f.id, event_id=event.id, sort_order=order)
        )
    _flush(session)
    return event


# ---------- 上报人 ----------


def withdraw(session: Session, ticket: Ticket, actor: User) -> TicketEvent:
    """撤回：只能在派单前。"""
    _require_state(ticket, TicketAction.WITHDRAW)
    _require_reporter(session, ticket, actor)
    return _record(session, ticket, TicketAction.WITHDRAW, actor)


def supplement(
    session: Session,
    ticket: Ticket,
    actor: User,
    *,
    content: str | None = None,
    file_ids: Sequence[uuid.UUID] = (),
) -> TicketEvent:
    """追加补充材料：文字 ≤200 字，照片与原有合计 ≤9 张。"""
    _require_state(ticket, TicketAction.SUPPLEMENT)
    report = _require_reporter(session, ticket, actor)
    content = _text(content, "补充说明", 200, required=False)
    if not content and not file_ids:
        raise invalid("请填写补充说明或添加照片")
    existing = session.scalar(
        select(func.count()).select_from(ReportMedia).where(ReportMedia.report_id == report.id)
    )
    files = load_own_files(session, actor, file_ids, max_count=MAX_PHOTOS - existing)
    event = _record(
        session,
        ticket,
        TicketAction.SUPPLEMENT,
        actor,
        remark=content,
        payload={"photo_count": len(files)},
    )
    for order, f in enumerate(files, start=existing):
        session.add(
            ReportMedia(
                report_id=report.id,
                file_id=f.id,
                is_supplement=True,
                event_id=event.id,
                sort_order=order,
            )
        )
    _flush(session)
    return event


def _check_rating(rating: int) -> None:
    if not isinstance(rating, int) or not 1 <= rating <= 5:
        raise invalid("评分为 1–5 星")


def rate(
    session: Session, ticket: Ticket, actor: User, *, rating: int, comment: str | None = None
) -> TicketEvent:
    """评价后归档。"""
    _require_state(ticket, TicketAction.RATE)
    _require_reporter(session, ticket, actor)
    _check_rating(rating)
    comment = _text(comment, "评价内容", 500, required=False)
    ticket.feedback_due_at = None
    session.add(Feedback(ticket_id=ticket.id, rating=rating, comment=comment))
    return _record(
        session, ticket, TicketAction.RATE, actor, remark=comment, payload={"rating": rating}
    )


def redo(session: Session, ticket: Ticket, actor: User, *, rating: int, reason: str) -> TicketEvent:
    """申请重办：评分 ≤2 星时可选，必须填原因，每张工单限 1 次。"""
    _require_state(ticket, TicketAction.REDO)
    _require_reporter(session, ticket, actor)
    _check_rating(rating)
    if rating > REDO_MAX_RATING:
        raise invalid(f"评分 {REDO_MAX_RATING} 星及以下才能申请重办")
    if ticket.is_redone:
        raise ConflictError("每张工单只能申请重办 1 次", code="REDO_LIMIT_REACHED")
    reason = _text(reason, "重办原因", 500, required=True)
    ticket.is_redone = True
    ticket.feedback_due_at = None
    return _record(
        session, ticket, TicketAction.REDO, actor, remark=reason, payload={"rating": rating}
    )


# ---------- 系统 ----------

AUTO_ARCHIVE_REMARK = "系统自动归档，无评价"


def auto_archive_due(session: Session, now: datetime | None = None) -> int:
    """把超过待反馈截止时间的工单自动归档，返回归档数量。由定时任务调用。"""
    now = now or clock.now()
    tickets = session.scalars(
        select(Ticket)
        .where(Ticket.status == TicketStatus.PENDING_FEEDBACK, Ticket.feedback_due_at <= now)
        .order_by(Ticket.id)
        .with_for_update(skip_locked=True)
    ).all()
    for ticket in tickets:
        ticket.feedback_due_at = None
        session.add(Feedback(ticket_id=ticket.id, rating=None, is_auto=True))
        _record(session, ticket, TicketAction.AUTO_ARCHIVE, None, remark=AUTO_ARCHIVE_REMARK)
    return len(tickets)


def get_ticket(session: Session, ticket_id: int) -> Ticket:
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise NotFoundError("工单不存在")
    return ticket
