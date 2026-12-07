"""文件上传与读取权限。

- 上传：只接受图片（按文件头判断类型，不信任客户端声明），大小受限。
- 读取：上传者本人可读；否则必须能查看引用该文件的工单（且有权查看其照片）。
- 小程序 <image> 和网页 <img> 不能带请求头，详情接口返回带短时签名的链接。
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.storage import ObjectStorage
from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.tokens import Audience, decode, encode
from app.modules.account.models import User
from app.modules.files.models import StoredFile
from app.modules.report.models import Report, ReportMedia
from app.modules.ticket.models import Ticket, TicketMedia
from app.modules.ticket.policy import Viewpoint, can_view_photos, can_view_ticket

# 渠道 → 该渠道下依次尝试的查看身份
CHANNEL_VIEWPOINTS = {
    "mp": (Viewpoint.REPORTER, Viewpoint.HANDLER),
    "admin": (Viewpoint.ADMIN,),
}


def detect_image(data: bytes) -> tuple[str, str] | None:
    """按文件头识别图片，返回 (content_type, 扩展名)。"""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def save_image(session: Session, storage: ObjectStorage, uploader: User, data: bytes) -> StoredFile:
    if not data:
        raise AppError("文件为空", code="EMPTY_FILE")
    if len(data) > get_settings().max_upload_bytes:
        raise AppError("图片过大，请压缩后再上传", code="FILE_TOO_LARGE", status_code=413)
    detected = detect_image(data)
    if detected is None:
        raise AppError("只支持 JPG、PNG、WEBP 图片", code="UNSUPPORTED_FILE_TYPE", status_code=415)
    content_type, ext = detected
    file_id = uuid.uuid4()
    today = clock.local_today()
    record = StoredFile(
        id=file_id,
        storage_key=f"{today:%Y/%m/%d}/{file_id}.{ext}",
        content_type=content_type,
        size_bytes=len(data),
        uploader_id=uploader.id,
    )
    session.add(record)
    session.flush()
    # 先写库再写文件：写文件失败则事务回滚；提交失败最多留下一个无引用的文件
    storage.put(record.storage_key, data, content_type)
    return record


def _referencing_tickets(session: Session, file_id: uuid.UUID) -> Iterable[Ticket]:
    report_tickets = (
        select(Report.ticket_id)
        .join(ReportMedia, ReportMedia.report_id == Report.id)
        .where(ReportMedia.file_id == file_id)
    )
    handled_tickets = select(TicketMedia.ticket_id).where(TicketMedia.file_id == file_id)
    return session.scalars(
        select(Ticket).where(Ticket.id.in_(report_tickets.union(handled_tickets)))
    ).all()


def can_read_file(session: Session, user: User, file: StoredFile, channel: str) -> bool:
    if file.uploader_id == user.id:
        return True
    for ticket in _referencing_tickets(session, file.id):
        for viewpoint in CHANNEL_VIEWPOINTS[channel]:
            if can_view_ticket(session, user, ticket, viewpoint) and can_view_photos(
                session, user, ticket, viewpoint
            ):
                return True
    return False


def get_file(session: Session, file_id: uuid.UUID) -> StoredFile:
    file = session.get(StoredFile, file_id)
    if file is None:
        raise NotFoundError("文件不存在")
    return file


def file_url(session: Session, user: User, file: StoredFile, channel: str) -> str:
    """检查权限后生成带短时签名的链接（相对路径），供详情接口返回给前端。"""
    if not can_read_file(session, user, file, channel):
        raise ForbiddenError("没有权限查看该照片")
    sig = encode(Audience.FILE, {"fid": str(file.id), "uid": user.id, "ch": channel}).token
    return f"/api/{channel}/files/{file.id}?sig={sig}"


def check_signature(sig: str, file_id: uuid.UUID, channel: str) -> None:
    claims = decode(sig, Audience.FILE)
    if claims.get("fid") != str(file_id) or claims.get("ch") != channel:
        raise UnauthorizedError("照片链接无效", code="TOKEN_INVALID")
