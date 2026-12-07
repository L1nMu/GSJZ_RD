"""文件接口：小程序上传 / 读取，管理端读取。"""

import uuid

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.adapters.storage import ObjectStorage, get_storage
from app.api.deps import authenticate_token, bearer_scheme, mp_user
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import ForbiddenError
from app.core.tokens import Audience
from app.modules.account.models import User
from app.modules.account.service import ADMIN_ROLES
from app.modules.files import service

mp_router = APIRouter(tags=["小程序 · 文件"])
admin_router = APIRouter(tags=["管理端 · 文件"])


class UploadedFile(BaseModel):
    id: uuid.UUID
    content_type: str
    size_bytes: int


@mp_router.post("/files", response_model=UploadedFile, status_code=201)
async def upload(
    file: UploadFile,
    user: User = Depends(mp_user),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> UploadedFile:
    """wx.uploadFile 上传单张照片（表单字段名 file），返回文件标识；提交上报时引用该标识。"""
    # 多读 1 字节用于判断是否超限，避免把超大文件整个读进内存
    data = await file.read(get_settings().max_upload_bytes + 1)
    record = service.save_image(db, storage, user, data)
    db.commit()
    return UploadedFile(
        id=record.id, content_type=record.content_type, size_bytes=record.size_bytes
    )


def _serve(
    channel: str,
    audience: Audience,
    file_id: uuid.UUID,
    sig: str | None,
    creds: HTTPAuthorizationCredentials | None,
    db: Session,
    storage: ObjectStorage,
) -> Response:
    file = service.get_file(db, file_id)
    if sig:
        service.check_signature(sig, file_id, channel)
    else:
        user = authenticate_token(db, creds, audience)
        if channel == "admin" and not user.role_set & ADMIN_ROLES:
            raise ForbiddenError("没有管理端权限")
        if not service.can_read_file(db, user, file, channel):
            raise ForbiddenError("没有权限查看该照片")
    return Response(
        content=storage.get(file.storage_key),
        media_type=file.content_type,
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )


@mp_router.get("/files/{file_id}", response_class=Response)
def read_mp(
    file_id: uuid.UUID,
    sig: str | None = Query(default=None, description="详情接口返回的签名"),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> Response:
    """读取照片：带签名链接（供 <image>），或携带小程序登录凭证。"""
    return _serve("mp", Audience.MP, file_id, sig, creds, db, storage)


@admin_router.get("/files/{file_id}", response_class=Response)
def read_admin(
    file_id: uuid.UUID,
    sig: str | None = Query(default=None, description="详情接口返回的签名"),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
) -> Response:
    """读取照片：带签名链接（供 <img>），或携带管理端登录凭证。"""
    return _serve("admin", Audience.ADMIN, file_id, sig, creds, db, storage)
