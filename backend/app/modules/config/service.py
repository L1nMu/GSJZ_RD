"""基础配置的读取。"""

from typing import Any

from sqlalchemy.orm import Session

from app.modules.config.models import Setting

DEFAULT_AUTO_ARCHIVE_HOURS = 72


def get_setting(session: Session, key: str, default: Any = None) -> Any:
    row = session.get(Setting, key)
    return default if row is None else row.value


def auto_archive_hours(session: Session) -> int:
    return int(get_setting(session, "auto_archive_hours", DEFAULT_AUTO_ARCHIVE_HOURS))
