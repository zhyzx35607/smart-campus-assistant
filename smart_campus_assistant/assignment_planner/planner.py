"""Simple deadline-ordered assignment planning and iCalendar export."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path


@dataclass(frozen=True)
class Assignment:
    title: str
    deadline: date
    estimated_minutes: int
    completed_minutes: int = 0

    @property
    def remaining_minutes(self) -> int:
        return max(0, self.estimated_minutes - self.completed_minutes)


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
            raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")

        assignments: list[Assignment] = []
        for row_number, row in enumerate(reader, start=2):
            title = (row.get("title") or "").strip()
            if not title:
                raise ValueError(f"Row {row_number}: title is required")
            try:
                deadline = date.fromisoformat((row.get("deadline") or "").strip())
                estimated = int((row.get("estimated_minutes") or "").strip())
                completed = int((row.get("completed_minutes") or "0").strip())
            except (ValueError, TypeError) as error:
                raise ValueError(f"Row {row_number}: enter a valid YYYY-MM-DD deadline and whole-minute estimates") from error
            if estimated <= 0 or completed < 0 or completed > estimated:
                raise ValueError(f"Row {row_number}: estimates must be positive and completed minutes between 0 and estimated minutes")
            assignments.append(Assignment(title, deadline, estimated, completed))
    return assignments


def plan_assignments(
    assignments: list[Assignment], daily_minutes: int, start: date | None = None
) -> Plan:
    """Allocate remaining work into daily budgets, honoring earliest deadlines first."""
    if daily_minutes <= 0:
        raise ValueError("daily_minutes must be positive")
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
                f"SUMMARY:{_escape_ical(f'Study: {block.assignment} ({block.minutes} min)')}",
                f"DESCRIPTION:{_escape_ical(f'{block.minutes} minutes planned. Date reminder only; no clock time was selected. Deadline: {block.deadline.isoformat()}.')}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ical(line) for line in lines) + "\r\n"
