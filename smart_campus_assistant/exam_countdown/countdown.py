"""个人考试倒计时与近期安排筛选。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any


def days_until(exam_date: date | str, today: date | None = None) -> int:
    """返回考试日期距今天的日历天数，过去的日期返回负数。"""
    target = date.fromisoformat(exam_date) if isinstance(exam_date, str) else exam_date
    current = today if today is not None else date.today()
    return (target - current).days


def upcoming_exams(
    items: Iterable[Mapping[str, Any]],
    today: date | None = None,
    limit: int = 3,
) -> list[Mapping[str, Any]]:
    """按考试日期和开始时间排序，返回未过期日期的前 limit 场考试。"""
    current = today if today is not None else date.today()
    upcoming = [item for item in items if date.fromisoformat(item["date"]) >= current]
    upcoming.sort(key=lambda item: (item["date"], str(item.get("start") or "")))
    return upcoming[:max(0, limit)]
