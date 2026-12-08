"""按本地日期展示课程作业截止时间。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def normalize_due_at(value: datetime) -> str:
    """将带时区的截止时间规范化为 UTC ISO 8601 字符串。"""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("截止时间必须包含时区偏移。")
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def resolve_timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("时区必须是有效的 IANA 时区名称。") from error


def classify_deadline(
    due_at: str,
    *,
    now: datetime,
    time_zone: ZoneInfo,
    completed: bool = False,
) -> str:
    """返回 completed、overdue、today、upcoming 或 later。"""
    if completed:
        return "completed"

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("当前时间必须包含时区偏移。")

    deadline = datetime.fromisoformat(due_at)
    if deadline.tzinfo is None or deadline.utcoffset() is None:
        raise ValueError("截止时间必须包含时区偏移。")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("当前时间必须包含时区偏移。")

    local_now = now.astimezone(time_zone)
    if deadline <= now:
        return "overdue"

    due_date = deadline.astimezone(time_zone).date()
    today = local_now.date()
    if due_date == today:
        return "today"
    if today < due_date <= today + timedelta(days=7):
        return "upcoming"
    return "later"
