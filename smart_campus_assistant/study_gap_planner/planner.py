"""查看课程空档并保存带冲突提示的自习计划。"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _as_date(value: date | str) -> date:
    if isinstance(value, datetime):
        raise TypeError("日期必须是不含时间的日期。")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as error:
        raise ValueError("日期格式必须为 YYYY-MM-DD。") from error


def _minutes(value: str) -> int:
    if not isinstance(value, str) or not _TIME.fullmatch(value):
        raise ValueError("时间格式必须为 24 小时制 HH:MM。")
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def _time_text(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"


@dataclass(frozen=True)
class StudyPlan:
    """一项自习任务。日期可传 date 或 YYYY-MM-DD 字符串。"""

    task: str
    date: date | str
    start: str
    end: str
    id: str | None = None

    def __post_init__(self) -> None:
        plan_date = _as_date(self.date)
        start, end = _minutes(self.start), _minutes(self.end)
        if not self.task.strip():
            raise ValueError("自习任务不能为空。")
        if end <= start:
            raise ValueError("结束时间必须晚于开始时间。")
        object.__setattr__(self, "date", plan_date)

    @property
    def duration_minutes(self) -> int:
        return _minutes(self.end) - _minutes(self.start)


@dataclass(frozen=True)
class FreeSlot:
    """某日连续的可安排时段。"""

    date: date
    start: str
    end: str

    @property
    def duration_minutes(self) -> int:
        return _minutes(self.end) - _minutes(self.start)


@dataclass(frozen=True)
class ScheduleConflict:
    """自习计划与一门课程或另一项自习计划的重叠信息。"""

    kind: str
    title: str
    start: str
    end: str


def _event_interval(event: object) -> tuple[date, int, int, str]:
    try:
        event_date = _as_date(event.date)
        start = _minutes(event.start)
        end = _minutes(event.end)
        title = str(event.course)
    except (AttributeError, TypeError) as error:
        raise ValueError("日历事件需要包含 date、start、end 和 course 字段。") from error
    if end <= start:
        raise ValueError("日历事件结束时间必须晚于开始时间。")
    return event_date, start, end, title


def find_free_slots(
    class_events: Iterable[object],
    target_date: date | str,
    *,
    day_start: str = "08:00",
    day_end: str = "22:00",
    minimum_minutes: int = 30,
    plans: Iterable[StudyPlan] = (),
) -> list[FreeSlot]:
    """返回当天未被课程或已保存计划占用的时间段。"""

    selected_date = _as_date(target_date)
    window_start, window_end = _minutes(day_start), _minutes(day_end)
    if window_end <= window_start:
        raise ValueError("每日结束时间必须晚于开始时间。")
    if minimum_minutes <= 0:
        raise ValueError("最短空档分钟数必须大于 0。")

    busy: list[tuple[int, int]] = []
    for event in class_events:
        event_date, start, end, _ = _event_interval(event)
        if event_date == selected_date and start < window_end and end > window_start:
            busy.append((max(start, window_start), min(end, window_end)))
    for plan in plans:
        if plan.date == selected_date:
            busy.append((max(_minutes(plan.start), window_start), min(_minutes(plan.end), window_end)))

    openings: list[FreeSlot] = []
    cursor = window_start
    for start, end in sorted(busy):
        if end <= window_start or start >= window_end:
            continue
        if start > cursor and start - cursor >= minimum_minutes:
            openings.append(FreeSlot(selected_date, _time_text(cursor), _time_text(start)))
        cursor = max(cursor, end)
    if window_end - cursor >= minimum_minutes:
        openings.append(FreeSlot(selected_date, _time_text(cursor), _time_text(window_end)))
    return openings


def check_conflicts(
    plan: StudyPlan,
    class_events: Iterable[object],
    plans: Iterable[StudyPlan] = (),
) -> tuple[ScheduleConflict, ...]:
    """列出计划与课程、其它计划发生的半开区间重叠。"""

    plan_start, plan_end = _minutes(plan.start), _minutes(plan.end)
    conflicts: list[ScheduleConflict] = []
    for event in class_events:
        event_date, start, end, title = _event_interval(event)
        if event_date == plan.date and start < plan_end and end > plan_start:
            conflicts.append(ScheduleConflict("课程", title, _time_text(start), _time_text(end)))
    for existing in plans:
        if existing.date != plan.date or (plan.id is not None and existing.id == plan.id):
            continue
        start, end = _minutes(existing.start), _minutes(existing.end)
        if start < plan_end and end > plan_start:
            conflicts.append(ScheduleConflict("自习计划", existing.task, existing.start, existing.end))
    return tuple(conflicts)
