"""Expand a weekly class timetable into dated events and an ICS calendar."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urlsplit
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
    teacher: str = ""
    details_url: str = ""
    week_parity: str | None = None


@dataclass(frozen=True)
class CalendarEvent:
    """A single dated class meeting within the selected term."""

    date: date
    start: str
    end: str
    course: str
    room: str = ""
    teacher: str = ""
    details_url: str = ""


_DEFAULT_COLUMNS = {
    "course": "course",
    "weekday": "weekday",
    "start": "start",
    "end": "end",
    "room": "room",
    "teaching_weeks": "teaching_weeks",
    "teacher": "teacher",
    "details_url": "details_url",
}
_TIME_FORMAT = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _parse_date(value: date | str, label: str) -> date:
    if isinstance(value, datetime):
        raise TypeError(f"{label} 必须是日期，不能包含时间。")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} 请使用 YYYY-MM-DD 格式。") from error


def _parse_week_selection(value: str, row_number: int) -> tuple[frozenset[int] | None, str | None]:
    value = value.strip()
    if not value:
        return None, None
    normalized = value.casefold()
    if normalized in {"odd", "odd week", "odd weeks", "单周", "奇数周"}:
        return None, "odd"
    if normalized in {"even", "even week", "even weeks", "双周", "偶数周"}:
        return None, "even"

    weeks: set[int] = set()
    for part in re.split(r"[,;]", value):
        part = part.strip()
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if not match:
            raise ValueError(f"第 {row_number} 行：教学周请使用 1-4;7 这样的格式。")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first:
            raise ValueError(f"第 {row_number} 行：教学周必须为正整数，且范围递增。")
        weeks.update(range(first, last + 1))
    return frozenset(weeks), None


def _parse_weeks(value: str, row_number: int) -> frozenset[int] | None:
    weeks, parity = _parse_week_selection(value, row_number)
    if parity:
        raise ValueError("单双周选择不能转换为固定周次。")
    return weeks


def parse_teaching_weeks(value: str) -> frozenset[int] | None:
    """Parse a week selection such as `1-4;7`, or return None for all weeks."""
    return _parse_weeks(value, 0)


def parse_week_selection(value: str) -> tuple[frozenset[int] | None, str | None]:
    """Parse fixed teaching weeks or an odd/even week selection."""
    return _parse_week_selection(value, 0)


def parse_timetable_csv(
    source: str,
    columns: Mapping[str, str] | None = None,
) -> list[ClassMeeting]:
    """Read CSV rows using canonical fields or an explicit field-to-header map.

    `columns` maps semantic names such as `course` or `weekday` to the exact
    CSV header chosen in the importer's column-mapping controls. The optional
    `teaching_weeks` field accepts values such as `1-4;7`, `odd`, or `even`.
    """
    selected_columns = {**_DEFAULT_COLUMNS, **(columns or {})}
    required = {"course", "weekday", "start", "end", "room"}
    if not required.issubset(selected_columns):
        raise ValueError("列映射必须包含课程、星期、开始时间、结束时间和教室。")

    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV 必须包含表头和至少一门课程。")
    headers = {header.strip().casefold(): header for header in reader.fieldnames if header}
    resolved: dict[str, str] = {}
    for field, header_name in selected_columns.items():
        if field not in {"course", "weekday", "start", "end", "room", "teaching_weeks", "teacher", "details_url"}:
            raise ValueError(f"课表列映射包含未知字段：{field}。")
        header = headers.get(header_name.strip().casefold())
        if header is None and field in required:
            raise ValueError(f"CSV 缺少映射到“{field}”的列“{header_name}”。")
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
            raise ValueError(f"第 {row_number} 行：星期请填写 1 到 7，星期一为 1。") from error
        start, end = values["start"], values["end"]
        course = values["course"]
        if not 1 <= weekday <= 7:
            raise ValueError(f"第 {row_number} 行：星期请填写 1 到 7，星期一为 1。")
        if not _TIME_FORMAT.fullmatch(start) or not _TIME_FORMAT.fullmatch(end) or start >= end:
            raise ValueError(f"第 {row_number} 行：开始和结束时间须为有效的 HH:MM，且结束时间晚于开始时间。")
        if not course:
            raise ValueError(f"第 {row_number} 行：课程名称不能为空。")
        details_url = values.get("details_url", "")
        if details_url:
            _validate_details_url(details_url, f"第 {row_number} 行课程详情链接")
        teaching_weeks, week_parity = _parse_week_selection(values.get("teaching_weeks", ""), row_number)
        meetings.append(
            ClassMeeting(
                course=course,
                weekday=weekday,
                start=start,
                end=end,
                room=values.get("room", ""),
                teaching_weeks=teaching_weeks,
                teacher=values.get("teacher", ""),
                details_url=details_url,
                week_parity=week_parity,
            )
        )
    if not meetings:
        raise ValueError("CSV 必须包含表头和至少一门课程。")
    return meetings


def _validate_meeting(meeting: ClassMeeting) -> None:
    if not 1 <= meeting.weekday <= 7:
        raise ValueError("星期请填写 1 到 7，星期一为 1。")
    if not meeting.course.strip():
        raise ValueError("课程名称不能为空。")
    if not _TIME_FORMAT.fullmatch(meeting.start) or not _TIME_FORMAT.fullmatch(meeting.end):
        raise ValueError("开始和结束时间须使用 24 小时制 HH:MM 格式。")
    if meeting.start >= meeting.end:
        raise ValueError("结束时间必须晚于开始时间。")
    if meeting.week_parity not in {None, "odd", "even"}:
        raise ValueError("单双周选择必须是 odd 或 even。")
    if meeting.details_url:
        _validate_details_url(meeting.details_url, "课程详情链接")


def _validate_details_url(value: str, label: str) -> None:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(character.isspace() for character in value):
        raise ValueError(f"{label} 必须是有效的 HTTP 或 HTTPS 链接。")


def expand_timetable(
    meetings: Iterable[ClassMeeting],
    term_start: date | str,
    term_end: date | str,
    teaching_weeks: Iterable[int] | None = None,
    skipped_dates: Iterable[date | str] = (),
    week_parity: str | None = None,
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
        raise ValueError("学期开始日期不能晚于结束日期。")
    first_monday = first - timedelta(days=first.weekday())

    selected_weeks = None if teaching_weeks is None else frozenset(teaching_weeks)
    if selected_weeks is not None and any(not isinstance(week, int) or week < 1 for week in selected_weeks):
        raise ValueError("教学周必须为正整数。")
    if week_parity not in {None, "odd", "even"}:
        raise ValueError("单双周选择必须是 odd 或 even。")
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
            if meeting.week_parity and week_number % 2 != (1 if meeting.week_parity == "odd" else 0):
                continue
            if week_parity and week_number % 2 != (1 if week_parity == "odd" else 0):
                continue
            events.append(
                CalendarEvent(
                    class_date,
                    meeting.start,
                    meeting.end,
                    meeting.course,
                    meeting.room,
                    meeting.teacher,
                    meeting.details_url,
                )
            )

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
    calendar_name: str = "个人课程表",
) -> str:
    """Serialize dated meetings as RFC 5545 events with UTC-aware times."""
    try:
        zone = ZoneInfo(time_zone)
    except (KeyError, ValueError) as error:
        raise ValueError("时区请填写有效的 IANA 时区名称，例如 Asia/Shanghai。") from error
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Nebula University//Class Calendar//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape_ics(calendar_name)}",
        f"X-WR-TIMEZONE:{_escape_ics(time_zone)}",
    ]
    duplicate_counts: dict[str, int] = {}
    for event in events:
        _validate_meeting(
            ClassMeeting(
                event.course,
                event.date.isoweekday(),
                event.start,
                event.end,
                event.room,
                teacher=event.teacher,
                details_url=event.details_url,
            )
        )
        local_start = datetime.combine(event.date, time.fromisoformat(event.start), tzinfo=zone)
        local_end = datetime.combine(event.date, time.fromisoformat(event.end), tzinfo=zone)
        identity = repr((
            event.date.isoformat(), event.start, event.end, event.course, event.room, event.teacher, event.details_url,
        ))
        duplicate_number = duplicate_counts.get(identity, 0) + 1
        duplicate_counts[identity] = duplicate_number
        uid = hashlib.sha256(repr((identity, duplicate_number)).encode()).hexdigest()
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
        if event.teacher:
            lines.append(f"DESCRIPTION:{_escape_ics(f'教师：{event.teacher}')}")
        if event.details_url:
            lines.append(f"URL:{event.details_url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(line for item in lines for line in _fold_ics_line(item)) + "\r\n"
