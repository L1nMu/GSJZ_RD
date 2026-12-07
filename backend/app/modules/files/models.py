"""已上传文件。

照片经后端中转写入存储（见 app/adapters/storage.py），这里记录存储键；上报、处置材料引用它。
"""

import uuid

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.orm import CreatedAtMixin


class StoredFile(CreatedAtMixin, Base):
    __tablename__ = "files"

    # 对外暴露的文件标识用 UUID，避免被枚举
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
