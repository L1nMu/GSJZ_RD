"""进程内定时任务（APScheduler）。

- 每 30 秒：发送到期的待发送短信（含失败重试）
- 每 5 分钟：待反馈超时的工单自动归档

各任务使用独立会话并自行提交；查询用 FOR UPDATE SKIP LOCKED，多个进程同时运行也不会重复处理。
"""

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.adapters.sms import get_sms_sender
from app.core.db import get_session_factory
from app.modules.notification.sms import process_pending
from app.modules.ticket.service import auto_archive_due

logger = logging.getLogger(__name__)


def send_pending_sms_job() -> int:
    with get_session_factory()() as session:
        count = process_pending(session, get_sms_sender())
        session.commit()
    return count


def auto_archive_job() -> int:
    with get_session_factory()() as session:
        count = auto_archive_due(session)
        session.commit()
    if count:
        logger.info("自动归档 %s 张工单", count)
    return count


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    common = {"max_instances": 1, "coalesce": True, "misfire_grace_time": 60}
    scheduler.add_job(send_pending_sms_job, "interval", seconds=30, id="send_sms", **common)
    scheduler.add_job(auto_archive_job, "interval", minutes=5, id="auto_archive", **common)
    return scheduler
