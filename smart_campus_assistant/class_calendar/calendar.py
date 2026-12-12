"""Expand a weekly class timetable into dated events and an ICS calendar."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class ClassMeeting:
    """One recurring weekly class, with optional week numbers for that row."""

    course: str
    weekday: int
    start: str
    end: str
    room: str = ""
    teaching_weeks: frozenset[int] | None = None


@dataclass(frozen=True)
class CalendarEvent:
    """A single dated class meeting within the selected term."""

    date: date
    start: str
    end: str
    course: str
    room: str = ""


_DEFAULT_COLUMNS = {
    "course": "course",
    "weekday": "weekday",
    "start": "start",
    "end": "end",
    "room": "room",
    "teaching_weeks": "teaching_weeks",
}
_TIME_FORMAT = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _parse_date(value: date | str, label: str) -> date:
    if isinstance(value, datetime):
        raise TypeError(f"{label} must be a date without a time.")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must use YYYY-MM-DD.") from error


def _parse_weeks(value: str, row_number: int) -> frozenset[int] | None:
    value = value.strip()
    if not value:
        raise ValueError(
            f"Row {row_number}: teaching weeks are required; use Weekly, Odd, Even, or week numbers."
        )
    if value.casefold() in {"weekly", "every week", "each week", "all weeks", "每周"}:
        return None

    weeks: set[int] = set()
    for part in re.split(r"[,;]", value):
        part = part.strip()
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if not match:
            raise ValueError(f"Row {row_number}: teaching weeks must look like 1-4;7.")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first:
            raise ValueError(f"Row {row_number}: teaching weeks must be positive ascending week numbers.")
        weeks.update(range(first, last + 1))
    return frozenset(weeks)


def parse_teaching_weeks(value: str) -> frozenset[int] | None:
    """Parse an explicit week selection, including `Weekly` for all weeks."""
    return _parse_weeks(value, 0)


def parse_timetable_csv(
    source: str,
    columns: Mapping[str, str] | None = None,
) -> list[ClassMeeting]:
    """Read CSV rows using canonical fields or an explicit field-to-header map.

    `columns` maps semantic names such as `course` or `weekday` to the exact
    CSV header chosen in the importer's column-mapping controls. The optional
    `teaching_weeks` field accepts `Weekly`, `Odd`, `Even`, or values such as `1-4;7`.
    """
    selected_columns = {**_DEFAULT_COLUMNS, **(columns or {})}
    required = {"course", "weekday", "start", "end", "room"}
    if not required.issubset(selected_columns):
        raise ValueError("Column mapping must include course, weekday, start, end, and room.")

    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV needs a header row and at least one class.")
    headers = {header.strip().casefold(): header for header in reader.fieldnames if header}
    resolved: dict[str, str] = {}
    for field, header_name in selected_columns.items():
        if field not in {"course", "weekday", "start", "end", "room", "teaching_weeks"}:
            raise ValueError(f"Unknown timetable field mapping: {field}.")
        header = headers.get(header_name.strip().casefold())
        if header is None and field in required:
            raise ValueError(f"CSV is missing the mapped {field} column '{header_name}'.")
        if header is not None:
            resolved[field] = header

    meetings: list[ClassMeeting] = []
    for row_number, row in enumerate(reader, start=2):
        if not any((value or "").strip() for value in row.values()):
            continue
        values = {field: (row.get(header) or "").strip() for field, header in resolved.items()}
        try:
            weekday = int(values["weekday"])
        except ValueError as error:
            raise ValueError(f"Row {row_number}: weekday must be 1 to 7, with Monday as 1.") from error
        start, end = values["start"], values["end"]
        course = values["course"]
        if not 1 <= weekday <= 7:
            raise ValueError(f"Row {row_number}: weekday must be 1 to 7, with Monday as 1.")
        if not _TIME_FORMAT.fullmatch(start) or not _TIME_FORMAT.fullmatch(end) or start >= end:
            raise ValueError(f"Row {row_number}: start and end must be valid HH:MM times, with end later.")
        if not course:
            raise ValueError(f"Row {row_number}: course is required.")
        meetings.append(
            ClassMeeting(
                course=course,
                weekday=weekday,
                start=start,
                end=end,
                room=values.get("room", ""),
                teaching_weeks=_parse_weeks(values.get("teaching_weeks", ""), row_number),
            )
        )
    if not meetings:
        raise ValueError("CSV needs a header row and at least one class.")
    return meetings


def _validate_meeting(meeting: ClassMeeting) -> None:
    if not 1 <= meeting.weekday <= 7:
        raise ValueError("weekday must be 1 to 7, with Monday as 1.")
    if not meeting.course.strip():
        raise ValueError("course is required.")
    if not _TIME_FORMAT.fullmatch(meeting.start) or not _TIME_FORMAT.fullmatch(meeting.end):
        raise ValueError("start and end must use 24-hour HH:MM time.")
    if meeting.start >= meeting.end:
        raise ValueError("end must be later than start.")


def expand_timetable(
    meetings: Iterable[ClassMeeting],
    term_start: date | str,
    term_end: date | str,
    teaching_weeks: Iterable[int] | None = None,
    skipped_dates: Iterable[date | str] = (),
) -> list[CalendarEvent]:
    """Expand recurring meetings inside inclusive term dates.

    Week 1 is the Monday-to-Sunday week containing `term_start`, even when its
    Monday falls before the inclusive term boundary. Selected teaching weeks
    and explicit skipped dates are applied before returning events. Row-level
    weeks from CSV further restrict a class.
    """
    first = _parse_date(term_start, "term_start")
    last = _parse_date(term_end, "term_end")
    if first > last:
        raise ValueError("term_start must be on or before term_end.")
    first_monday = first - timedelta(days=first.weekday())

    selected_weeks = None if teaching_weeks is None else frozenset(teaching_weeks)
    if selected_weeks is not None and any(not isinstance(week, int) or week < 1 for week in selected_weeks):
        raise ValueError("teaching weeks must be positive integers.")
    skipped = {_parse_date(value, "skipped date") for value in skipped_dates}

    events: list[CalendarEvent] = []
    for meeting in meetings:
        _validate_meeting(meeting)
        for offset in range((last - first).days + 1):
            class_date = first + timedelta(days=offset)
            week_number = (class_date - first_monday).days // 7 + 1
            if class_date.isoweekday() != meeting.weekday or class_date in skipped:
                continue
            if selected_weeks is not None and week_number not in selected_weeks:
                continue
            if meeting.teaching_weeks is not None and week_number not in meeting.teaching_weeks:
                continue
            events.append(CalendarEvent(class_date, meeting.start, meeting.end, meeting.course, meeting.room))

    return sorted(events, key=lambda event: (event.date, event.start, event.course, event.room))


def _escape_ics(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_ics_line(line: str) -> list[str]:
    folded: list[str] = []
    current = ""
    byte_count = 0
    for character in line:
        char_bytes = len(character.encode("utf-8"))
        if byte_count + char_bytes > 75:
            folded.append(current)
            current = " "
            byte_count = 1
        current += character
        byte_count += char_bytes
    folded.append(current)
    return folded


def build_ics(
    events: Iterable[CalendarEvent],
    time_zone: str,
    calendar_name: str = "Class timetable",
) -> str:
    """Serialize dated meetings as RFC 5545 events with UTC-aware times."""
    zone = ZoneInfo(time_zone)
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Nebula University//Class Calendar//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape_ics(calendar_name)}",
        f"X-WR-TIMEZONE:{_escape_ics(time_zone)}",
    ]
    for index, event in enumerate(events):
        _validate_meeting(ClassMeeting(event.course, event.date.isoweekday(), event.start, event.end, event.room))
        local_start = datetime.combine(event.date, time.fromisoformat(event.start), tzinfo=zone)
        local_end = datetime.combine(event.date, time.fromisoformat(event.end), tzinfo=zone)
        stable_key = "\0".join((str(index), event.date.isoformat(), event.start, event.end, event.course, event.room))
        uid = hashlib.sha256(stable_key.encode("utf-8")).hexdigest()
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}@smart-campus-assistant",
                f"DTSTAMP:{now}",
                f"DTSTART:{local_start.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{local_end.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{_escape_ics(event.course)}",
            ]
        )
        if event.room:
            lines.append(f"LOCATION:{_escape_ics(event.room)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(line for item in lines for line in _fold_ics_line(item)) + "\r\n"
