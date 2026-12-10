"""个人考试安排共享的轻量日期和区间计算。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any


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
