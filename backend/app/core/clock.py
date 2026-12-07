"""统一取当前时间，便于测试替换。业务时间一律带时区。"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

# 学校所在时区，用于工单号日期等"本地日期"
LOCAL_TZ = ZoneInfo("Asia/Shanghai")


def now() -> datetime:
    return datetime.now(UTC)


def local_today() -> date:
    return now().astimezone(LOCAL_TZ).date()
