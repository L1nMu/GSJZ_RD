"""短信排队与发送。

业务操作只调用 queue_sms 写一条待发送记录（与业务同事务）；定时任务调用 process_pending
真正发送。发送失败自动重试 3 次（间隔递增），每次结果都记录在 SmsLog；短信失败不影响工单。
"""

import logging
import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.sms import SmsSender
from app.core import clock
from app.modules.config.service import get_setting
from app.modules.notification.models import SmsLog, SmsStatus

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
# 第 n 次失败后等待多久重试
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
BATCH_SIZE = 50

_SUFFIX = "请进入小程序查看。"
# 短信只写类型和工单号，不含隐患细节。系统参数 sms_template.<key> 可覆盖
DEFAULT_TEMPLATES: dict[str, str] = {
    "emergency_report": "【校园隐患】收到紧急求助工单（{ticket_no}），" + _SUFFIX,
    "dispatch": "【校园隐患】您部门有新的{category}工单（{ticket_no}），" + _SUFFIX,
    "reject": "【校园隐患】您上报的{category}工单（{ticket_no}）未予受理，" + _SUFFIX,
    "resolve": "【校园隐患】您上报的{category}工单（{ticket_no}）已处置完成，" + _SUFFIX,
    "redo": "【校园隐患】工单（{ticket_no}）上报人申请重办，" + _SUFFIX,
}

_PHONE_RE = re.compile(r"^1\d{10}$")


class _Blank(dict):
    def __missing__(self, key: str) -> str:
        return ""


def render(session: Session, template: str, params: dict[str, Any]) -> str:
    text = get_setting(session, f"sms_template.{template}") or DEFAULT_TEMPLATES.get(template)
    if not text:
        raise KeyError(f"未知短信模板：{template}")
    return str(text).format_map(_Blank(params))


def queue_sms(
    session: Session,
    phone: str | None,
    template: str,
    params: dict[str, Any],
    *,
    event_id: int | None = None,
) -> SmsLog | None:
    """写一条待发送短信。手机号为空或格式不对时跳过（记日志），不影响业务。"""
    phone = (phone or "").strip()
    if not _PHONE_RE.match(phone):
        logger.warning("跳过短信：手机号无效（模板 %s，事件 %s）", template, event_id)
        return None
    log = SmsLog(
        phone=phone,
        template=template,
        content=render(session, template, params),
        event_id=event_id,
        status=SmsStatus.PENDING,
        next_retry_at=clock.now(),
    )
    session.add(log)
    session.flush()
    return log


def process_pending(session: Session, sender: SmsSender, now: datetime | None = None) -> int:
    """发送到期的待发送短信，返回本次处理条数。多进程并发时用 SKIP LOCKED 避免重复发送。"""
    now = now or clock.now()
    logs = session.scalars(
        select(SmsLog)
        .where(SmsLog.status == SmsStatus.PENDING, SmsLog.next_retry_at <= now)
        .order_by(SmsLog.next_retry_at, SmsLog.id)
        .limit(BATCH_SIZE)
        .with_for_update(skip_locked=True)
    ).all()
    for log in logs:
        try:
            result = sender.send(log.phone, log.content)
            ok, message = result.ok, result.message
        except Exception as exc:  # 网关异常按发送失败处理
            logger.exception("短信发送异常：SmsLog %s", log.id)
            ok, message = False, f"{type(exc).__name__}: {exc}"
        log.response = message[:1000] if message else None
        if ok:
            log.status = SmsStatus.SENT
            log.next_retry_at = None
            continue
        log.retry_count += 1
        if log.retry_count > MAX_RETRIES:
            log.status = SmsStatus.FAILED
            log.next_retry_at = None
            logger.error("短信最终发送失败：SmsLog %s", log.id)
        else:
            log.next_retry_at = now + RETRY_DELAYS[log.retry_count - 1]
    session.flush()
    return len(logs)
