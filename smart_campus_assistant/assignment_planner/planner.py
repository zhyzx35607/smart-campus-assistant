"""Simple deadline-ordered assignment planning and iCalendar export."""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5


@dataclass(frozen=True)
class Assignment:
    title: str
    deadline: date
    estimated_minutes: int
    completed_minutes: int = 0
    course: str = ""
    completed: bool = False
    assignment_id: str = ""

    @property
    def remaining_minutes(self) -> int:
        return 0 if self.completed else max(0, self.estimated_minutes - self.completed_minutes)


@dataclass(frozen=True)
class StudyBlock:
    day: date
    assignment: str
    minutes: int
    deadline: date


@dataclass(frozen=True)
class UnscheduledWork:
    assignment: str
    deadline: date
    minutes: int


@dataclass(frozen=True)
class Plan:
    blocks: tuple[StudyBlock, ...]
    unscheduled: tuple[UnscheduledWork, ...]
    daily_minutes: int

    @property
    def daily_totals(self) -> dict[date, int]:
        totals: dict[date, int] = {}
        for block in self.blocks:
            totals[block.day] = totals.get(block.day, 0) + block.minutes
        return totals


def load_assignments(path: str | Path) -> list[Assignment]:
    """Load title,deadline,estimated_minutes and optional completed_minutes CSV rows."""
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        required = {"title", "deadline", "estimated_minutes"}
        headers = set(reader.fieldnames or ())
        missing = required - headers
        if missing:
            raise ValueError(f"CSV 缺少必填列：{', '.join(sorted(missing))}")

        assignments: list[Assignment] = []
        for row_number, row in enumerate(reader, start=2):
            title = (row.get("title") or "").strip()
            if not title:
                raise ValueError(f"第 {row_number} 行：作业标题不能为空")
            try:
                deadline = date.fromisoformat((row.get("deadline") or "").strip())
                estimated = int((row.get("estimated_minutes") or "").strip())
                completed = int((row.get("completed_minutes") or "0").strip())
            except (ValueError, TypeError) as error:
                raise ValueError(f"第 {row_number} 行：请填写有效的 YYYY-MM-DD 截止日期，并以整数分钟填写用时") from error
            if estimated <= 0 or completed < 0 or completed > estimated:
                raise ValueError(f"第 {row_number} 行：预计用时必须大于 0，已完成用时必须介于 0 和预计用时之间")
            assignments.append(
                Assignment(
                    title, deadline, estimated, completed,
                    course=(row.get("course") or "").strip(),
                    completed=(row.get("completed") or "").strip().casefold() in {"1", "true", "yes", "是"},
                    assignment_id=(row.get("assignment_id") or "").strip(),
                )
            )
    return assignments


def default_store_path() -> Path:
    """Return the per-user JSON file used by the assignment CLI."""
    configured = os.environ.get("ASSIGNMENT_PLANNER_FILE")
    if configured:
        return Path(configured).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return data_home / "smart-campus-assistant" / "assignments.json"


def load_personal_assignments(path: str | Path) -> list[Assignment]:
    """Load the user's saved assignments, returning an empty list for a new store."""
    store = Path(path)
    if not store.exists():
        return []
    rows = json.loads(store.read_text(encoding="utf-8"))
    assignments: list[Assignment] = []
    used_ids: set[str] = set()
    for index, row in enumerate(rows):
        assignment_id = str(row.get("assignment_id") or "").strip()
        assignment = Assignment(
            title=row["title"],
            deadline=date.fromisoformat(row["deadline"]),
            estimated_minutes=int(row["estimated_minutes"]),
            completed_minutes=int(row.get("completed_minutes", 0)),
            course=row.get("course", ""),
            completed=bool(row.get("completed", False)),
            assignment_id=assignment_id,
        )
        if not assignment_id or assignment_id in used_ids:
            # Older stores did not include an ID. Deriving one from the row
            # keeps repeated reads stable until the store is next written.
            identity = json.dumps(
                {
                    "index": index,
                    "title": assignment.title,
                    "course": assignment.course,
                    "deadline": assignment.deadline.isoformat(),
                    "estimated_minutes": assignment.estimated_minutes,
                    "completed_minutes": assignment.completed_minutes,
                    "completed": assignment.completed,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            assignment_id = uuid5(NAMESPACE_URL, identity).hex
            while assignment_id in used_ids:
                assignment_id = uuid5(NAMESPACE_URL, f"{identity}:{assignment_id}").hex
            assignment = replace(assignment, assignment_id=assignment_id)
        used_ids.add(assignment_id)
        assignments.append(assignment)
    return assignments


def save_personal_assignments(path: str | Path, assignments: list[Assignment]) -> None:
    """Persist assignments as a small, readable per-user JSON file."""
    store = Path(path)
    store.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    used_ids: set[str] = set()
    for index, item in enumerate(assignments):
        assignment_id = str(item.assignment_id or "").strip()
        if not assignment_id or assignment_id in used_ids:
            assignment_id = uuid4().hex
            while assignment_id in used_ids:
                assignment_id = uuid4().hex
            item = replace(item, assignment_id=assignment_id)
            assignments[index] = item
        used_ids.add(assignment_id)
        rows.append(
            {
                "assignment_id": assignment_id,
                "title": item.title,
                "course": item.course,
                "deadline": item.deadline.isoformat(),
                "estimated_minutes": item.estimated_minutes,
                "completed_minutes": item.completed_minutes,
                "completed": item.completed,
            }
        )
    temporary = store.with_suffix(store.suffix + ".tmp")
    temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(store)


def filter_assignments(assignments: list[Assignment], course: str | None = None) -> list[Assignment]:
    """Return assignments for a course (case-insensitive), ordered by deadline."""
    selected = assignments
    if course:
        selected = [item for item in assignments if item.course.casefold() == course.strip().casefold()]
    return sorted(selected, key=lambda item: (item.deadline, item.title.casefold()))


def add_assignment(
    assignments: list[Assignment], title: str, course: str, deadline: date, estimated_minutes: int
) -> Assignment:
    if not title.strip():
        raise ValueError("作业标题不能为空")
    if estimated_minutes <= 0:
        raise ValueError("预计用时必须大于 0")
    assignment = Assignment(
        title=title.strip(), course=course.strip(), deadline=deadline,
        estimated_minutes=estimated_minutes, assignment_id=uuid4().hex,
    )
    assignments.append(assignment)
    return assignment


def update_assignment(
    assignments: list[Assignment], assignment_id: str, **changes: object
) -> Assignment:
    for index, item in enumerate(assignments):
        if item.assignment_id == assignment_id:
            updated = Assignment(
                title=str(changes.get("title", item.title)).strip(),
                course=str(changes.get("course", item.course)).strip(),
                deadline=changes.get("deadline", item.deadline),  # type: ignore[arg-type]
                estimated_minutes=int(changes.get("estimated_minutes", item.estimated_minutes)),
                completed_minutes=int(changes.get("completed_minutes", item.completed_minutes)),
                completed=bool(changes.get("completed", item.completed)),
                assignment_id=item.assignment_id,
            )
            if not updated.title:
                raise ValueError("作业标题不能为空")
            if updated.estimated_minutes <= 0 or not 0 <= updated.completed_minutes <= updated.estimated_minutes:
                raise ValueError("预计用时必须大于 0，已完成用时须介于 0 和预计用时之间")
            assignments[index] = updated
            return updated
    raise ValueError(f"找不到作业：{assignment_id}")


def plan_assignments(
    assignments: list[Assignment], daily_minutes: int, start: date | None = None
) -> Plan:
    """Allocate remaining work into daily budgets, honoring earliest deadlines first."""
    if daily_minutes <= 0:
        raise ValueError("每日可用分钟数必须大于 0")
    first_day = start or date.today()
    ordered = sorted(assignments, key=lambda item: (item.deadline, item.title.casefold()))
    used: dict[date, int] = {}
    blocks: list[StudyBlock] = []
    unscheduled: list[UnscheduledWork] = []

    for assignment in ordered:
        remaining = assignment.remaining_minutes
        day = first_day
        while remaining and day <= assignment.deadline:
            available = daily_minutes - used.get(day, 0)
            if available:
                minutes = min(available, remaining)
                blocks.append(StudyBlock(day, assignment.title, minutes, assignment.deadline))
                used[day] = used.get(day, 0) + minutes
                remaining -= minutes
            day += timedelta(days=1)
        if remaining:
            unscheduled.append(UnscheduledWork(assignment.title, assignment.deadline, remaining))

    return Plan(tuple(blocks), tuple(unscheduled), daily_minutes)


def _escape_ical(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _fold_ical(line: str) -> str:
    """Fold an iCalendar content line without splitting a UTF-8 character."""
    output: list[str] = []
    current = ""
    width = 0
    for character in line:
        size = len(character.encode("utf-8"))
        if width + size > 75:
            output.append(current)
            current = " "
            width = 1
        current += character
        width += size
    output.append(current)
    return "\r\n".join(output)


def to_icalendar(plan: Plan) -> str:
    """Return a standards-based calendar with date-only study reminders.

    No study start time is invented: each event marks the date and carries the
    planned minutes in its title and description.
    """
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Smart Campus Assistant//Assignment Planner//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for index, block in enumerate(plan.blocks, start=1):
        next_day = block.day + timedelta(days=1)
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:assignment-{index}-{block.day:%Y%m%d}@smart-campus-assistant",
                f"DTSTAMP:{date.today():%Y%m%d}T000000Z",
                f"DTSTART;VALUE=DATE:{block.day:%Y%m%d}",
                f"DTEND;VALUE=DATE:{next_day:%Y%m%d}",
                f"SUMMARY:{_escape_ical(f'学习：{block.assignment}（{block.minutes} 分钟）')}",
                f"DESCRIPTION:{_escape_ical(f'计划学习 {block.minutes} 分钟。仅提醒学习日期，未设置具体时间。截止日期：{block.deadline.isoformat()}。')}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ical(line) for line in lines) + "\r\n"


def assignments_to_icalendar(assignments: list[Assignment]) -> str:
    """Export assignment deadlines as all-day calendar reminders."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Smart Campus Assistant//Assignment Deadlines//ZH-CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for item in filter_assignments(assignments):
        next_day = item.deadline + timedelta(days=1)
        description = f"课程：{item.course or '未填写课程'}；预计用时：{item.estimated_minutes} 分钟；状态：{'已完成' if item.completed else '待完成'}"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{item.assignment_id or uuid4().hex}@smart-campus-assistant",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{item.deadline:%Y%m%d}",
                f"DTEND;VALUE=DATE:{next_day:%Y%m%d}",
                f"SUMMARY:{_escape_ical(f'作业截止：{item.title}')}",
                f"DESCRIPTION:{_escape_ical(description)}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ical(line) for line in lines) + "\r\n"
