"""作业看板对共享课程作业记录执行筛选、排序和进度计算。"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def normalize_steps(steps: Iterable[Any] | None) -> list[dict[str, Any]]:
    """规范化一组作业步骤，为新步骤生成稳定 ID，并拒绝重复 ID。"""
    normalized = []
    seen_ids: set[str] = set()
    for step in steps or ():
        value = step.model_dump() if hasattr(step, "model_dump") else dict(step)
        step_id = str(value.get("id") or uuid4().hex).strip()
        if step_id in seen_ids:
            raise ValueError("作业步骤 ID 不能重复。")
        seen_ids.add(step_id)
        normalized.append({
            "id": step_id,
            "text": str(value.get("text", "")).strip(),
            "completed": bool(value.get("completed", False)),
        })
    return normalized


def assignment_progress(steps: Iterable[dict[str, Any]]) -> int:
    """返回步骤完成百分比；没有步骤时为 0。"""
    values = list(steps)
    if not values:
        return 0
    completed = sum(bool(step["completed"]) for step in values)
    return round(completed * 100 / len(values))


def sort_assignments(assignments: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """按未完成状态、截止时间和优先级稳定排序。"""
    return sorted(
        assignments,
        key=lambda item: (
            bool(item.get("completed", False)),
            _instant(item["due_at"]),
            PRIORITY_ORDER.get(item.get("priority", "medium"), 1),
            str(item.get("title", "")).casefold(),
        ),
    )


def filter_assignments(
    assignments: Iterable[dict[str, Any]],
    *,
    course: str | None = None,
    priority: str | None = None,
    due_group: str | None = None,
    due_from: str | date | None = None,
    due_to: str | date | None = None,
    time_zone: ZoneInfo | None = None,
) -> list[dict[str, Any]]:
    """按课程、优先级、本地截止日期或截止分组筛选共享作业记录。"""
    start = _date_value(due_from)
    end = _date_value(due_to)
    if start and end and start > end:
        raise ValueError("截止日期起始日不能晚于结束日。")
    zone = time_zone or ZoneInfo("Asia/Shanghai")
    selected = []
    for item in assignments:
        if course and str(item.get("course", "")).casefold() != course.strip().casefold():
            continue
        if priority and item.get("priority", "medium") != priority:
            continue
        if due_group and item.get("due_group") != due_group:
            continue
        due_day = datetime.fromisoformat(str(item["due_at"])).astimezone(zone).date()
        if start and due_day < start:
            continue
        if end and due_day > end:
            continue
        selected.append(item)
    return sort_assignments(selected)


def _date_value(value: str | date | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("截止日期必须使用 YYYY-MM-DD 格式。") from error


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value)
