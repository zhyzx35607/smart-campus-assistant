"""个人考试安排共享的轻量日期和区间计算。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any


def filter_by_date(
    exams: Iterable[Mapping[str, Any]],
    *,
    on: date | str | None = None,
    from_date: date | str | None = None,
    to_date: date | str | None = None,
) -> list[Mapping[str, Any]]:
    """按单日或含首尾的日期区间筛选考试安排。"""
    selected = _as_date(on) if on is not None else None
    start = _as_date(from_date) if from_date is not None else None
    end = _as_date(to_date) if to_date is not None else None
    if selected is not None and (start is not None or end is not None):
        raise ValueError("单日筛选不能与日期范围同时使用。")
    if start is not None and end is not None and start > end:
        raise ValueError("开始日期不能晚于结束日期。")

    result = []
    for exam in exams:
        exam_date = _as_date(exam["date"])
        if selected is not None and exam_date != selected:
            continue
        if start is not None and exam_date < start:
            continue
        if end is not None and exam_date > end:
            continue
        result.append(exam)
    return result


def _as_date(value: date | str) -> date:
    return date.fromisoformat(value) if isinstance(value, str) else value


def overlap_pairs(
    exams: Iterable[Mapping[str, Any]],
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """返回实际时间区间相交的考试对，首尾相接不算冲突。"""
    items = list(exams)
    intervals = []
    for exam in items:
        start = datetime.fromisoformat(f"{exam['date']}T{exam['start']}")
        end = start + timedelta(minutes=int(exam["duration_minutes"]))
        intervals.append((start, end))
    return [
        (items[left], items[right])
        for left in range(len(items))
        for right in range(left + 1, len(items))
        if max(intervals[left][0], intervals[right][0]) < min(intervals[left][1], intervals[right][1])
    ]
