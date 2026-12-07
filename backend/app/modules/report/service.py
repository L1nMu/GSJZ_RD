"""上报：创建上报的同时创建工单（MVP 一条上报对应一张新工单）。"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError
from app.modules.account.models import User
from app.modules.config.models import Building, Category, Floor
from app.modules.report.models import Report, ReportMedia
from app.modules.ticket import service as ticket_service

RATE_LIMIT_COUNT = 3
RATE_LIMIT_WINDOW = timedelta(minutes=1)
SUPPORTED_COORD_SYSTEMS = {"gcj02", "wgs84"}


@dataclass
class ReportInput:
    category_id: int
    description: str
    building_id: int
    floor_id: int | None = None
    location_note: str | None = None
    is_anonymous: bool = False
    file_ids: Sequence[uuid.UUID] = field(default_factory=list)
    longitude: float | None = None
    latitude: float | None = None
    coord_system: str | None = None
    location_accuracy: float | None = None


def _invalid(message: str, code: str = "INVALID_ARGUMENT") -> AppError:
    return AppError(message, code=code)


def submit_report(session: Session, reporter: User, data: ReportInput) -> Report:
    """校验并创建上报 + 工单（已上报），记录提交事件。调用方负责提交事务。"""
    # 同一账号 1 分钟内最多 3 条，防止误触重复提交
    recent = session.scalar(
        select(func.count())
        .select_from(Report)
        .where(
            Report.reporter_id == reporter.id,
            Report.reported_at > clock.now() - RATE_LIMIT_WINDOW,
        )
    )
    if recent >= RATE_LIMIT_COUNT:
        raise AppError("提交过于频繁，请稍后再试", code="TOO_MANY_REPORTS", status_code=429)

    category = session.get(Category, data.category_id)
    if category is None or not category.is_active:
        raise _invalid("请选择有效的隐患类型", "INVALID_CATEGORY")
    building = session.get(Building, data.building_id)
    if building is None or not building.is_active:
        raise _invalid("请选择有效的楼栋", "INVALID_BUILDING")
    floor: Floor | None = None
    if data.floor_id is not None:
        floor = session.get(Floor, data.floor_id)
        if floor is None or floor.building_id != building.id:
            raise _invalid("楼层不属于所选楼栋", "INVALID_FLOOR")

    description = (data.description or "").strip()
    if not 1 <= len(description) <= 200:
        raise _invalid("问题描述为 1–200 字")
    location_note = (data.location_note or "").strip() or None
    if location_note and len(location_note) > 50:
        raise _invalid("位置补充说明不能超过 50 字")

    files = ticket_service.load_own_files(
        session, reporter, data.file_ids, max_count=ticket_service.MAX_PHOTOS
    )
    if category.photo_required and not files:
        raise _invalid(f"“{category.name}”至少需要 1 张照片", "PHOTO_REQUIRED")

    has_coords = data.longitude is not None and data.latitude is not None
    if has_coords:
        if not (-180 <= data.longitude <= 180 and -90 <= data.latitude <= 90):
            raise _invalid("定位坐标无效")
        if data.coord_system not in SUPPORTED_COORD_SYSTEMS:
            raise _invalid("缺少或不支持的坐标系")

    ticket = ticket_service.create_ticket(
        session, category=category, building=building, floor=floor
    )
    report = Report(
        ticket_id=ticket.id,
        reporter_id=reporter.id,
        is_anonymous=data.is_anonymous,
        category_id=category.id,
        description=description,
        building_id=building.id,
        floor_id=floor.id if floor else None,
        location_note=location_note,
        longitude=data.longitude if has_coords else None,
        latitude=data.latitude if has_coords else None,
        coord_system=data.coord_system if has_coords else None,
        location_accuracy=data.location_accuracy if has_coords else None,
        media=[ReportMedia(file_id=f.id, sort_order=i) for i, f in enumerate(files)],
    )
    session.add(report)
    session.flush()
    ticket_service.record_submitted(session, ticket, reporter)
    return report
