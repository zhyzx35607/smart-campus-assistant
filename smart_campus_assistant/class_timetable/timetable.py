"""Core semester timetable import, expansion, overlap, and ICS functions."""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class ClassMeeting:
    """One recurring class, optionally restricted to selected teaching weeks."""

    course: str
    weekday: int
    start: str
    end: str
    room: str = ""
    teaching_weeks: frozenset[int] | None = None
    week_parity: str | None = None
    teacher: str = ""
    details_url: str = ""
    meeting_id: str = ""


@dataclass(frozen=True)
class CalendarEvent:
    """A class meeting on an actual date within the semester."""

    date: date
    start: str
    end: str
    course: str
    room: str = ""
    teacher: str = ""
    details_url: str = ""
    meeting_id: str = ""


@dataclass(frozen=True)
class Overlap:
    """Two classes whose time intervals intersect on the same date."""

    first: CalendarEvent
    second: CalendarEvent


_FIELDS = {"course", "weekday", "start", "end", "room", "teaching_weeks", "teacher", "details_url", "meeting_id"}
_REQUIRED = {"course", "weekday", "start", "end", "room"}
_DEFAULT_COLUMNS = {field: field for field in _FIELDS}
_DEFAULT_COLUMNS["teaching_weeks"] = "Teaching Weeks"
_DEFAULT_COLUMNS["teacher"] = "Teacher"
_DEFAULT_COLUMNS["details_url"] = "Details URL"
_DEFAULT_COLUMNS["meeting_id"] = "Meeting ID"
_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_DAY_NAMES = {
    "mon": 1, "monday": 1,
    "tue": 2, "tues": 2, "tuesday": 2,
    "wed": 3, "wednesday": 3,
    "thu": 4, "thur": 4, "thurs": 4, "thursday": 4,
    "fri": 5, "friday": 5,
    "sat": 6, "saturday": 6,
    "sun": 7, "sunday": 7,
}


def _stable_hash(value: str) -> str:
    """Return the same stable 64-bit identifier in the Python and browser exporters."""
    result = 14_695_981_039_346_656_037
    for byte in value.encode("utf-8"):
        result = ((result ^ byte) * 1_099_511_628_211) & 0xFFFF_FFFF_FFFF_FFFF
    return f"{result:016x}"


def _stable_meeting_id(course: str, weekday: int, start: str, end: str, room: str) -> str:
    """Create a deterministic ID when a CSV does not provide a course identifier."""
    identity = "\0".join((course, str(weekday), start, end, room))
    return f"meeting-{_stable_hash(identity)}"


def parse_week_selection(value: str) -> tuple[frozenset[int] | None, str | None]:
    """Parse blank, numeric ranges (``1-4;7``), or alternating ``odd``/``even``."""
    value = value.strip().casefold()
    if not value:
        return None, None
    if value in {"odd", "even"}:
        return None, value
    weeks: set[int] = set()
    for part in re.split(r"[,;]", value):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
        if not match:
            raise ValueError("教学周请填写 1-4;7 这样的范围，或 odd/even。")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first:
            raise ValueError("教学周范围必须为正整数，且按升序填写。")
        weeks.update(range(first, last + 1))
    return frozenset(weeks), None


def _weekday(value: str, row_number: int) -> int:
    normalized = value.strip().casefold()
    if normalized in _DAY_NAMES:
        return _DAY_NAMES[normalized]
    try:
        day = int(normalized)
    except ValueError as error:
        raise ValueError(f"第 {row_number} 行：星期请填写星期名称或 1 到 7 的数字，星期一为 1。") from error
    if not 1 <= day <= 7:
        raise ValueError(f"第 {row_number} 行：星期请填写星期名称或 1 到 7 的数字，星期一为 1。")
    return day


def parse_timetable_csv(source: str, columns: Mapping[str, str] | None = None) -> list[ClassMeeting]:
    """Parse CSV with an optional semantic-field to header mapping."""
    selected = {**_DEFAULT_COLUMNS, **(columns or {})}
    unknown = set(selected) - _FIELDS
    if unknown:
        raise ValueError(f"课表列映射包含未知字段：{min(unknown)}。")
    if not _REQUIRED.issubset(selected):
        raise ValueError("列映射必须包含课程、星期、开始时间、结束时间和教室。")

    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV 必须包含表头和至少一门课程。")
    headers = {name.strip().casefold(): name for name in reader.fieldnames if name}
    resolved: dict[str, str] = {}
    for field, header_name in selected.items():
        header = headers.get(header_name.strip().casefold())
        if header is None and field == "teaching_weeks" and header_name == "Teaching Weeks":
            header = headers.get("teaching_weeks")
        if header is None and field in _REQUIRED:
            raise ValueError(f"CSV 缺少映射到“{field}”的列“{header_name}”。")
        if header is not None:
            resolved[field] = header

    meetings: list[ClassMeeting] = []
    seen_ids: set[str] = set()
    for row_number, row in enumerate(reader, 2):
        values = {field: (row.get(header) or "").strip() for field, header in resolved.items()}
        if not any(values.values()):
            continue
        course, start, end = values.get("course", ""), values.get("start", ""), values.get("end", "")
        if not course:
            raise ValueError(f"第 {row_number} 行：课程名称不能为空。")
        if not _TIME.fullmatch(start) or not _TIME.fullmatch(end) or start >= end:
            raise ValueError(f"第 {row_number} 行：开始和结束时间须为有效的 HH:MM，且结束时间晚于开始时间。")
        details_url = values.get("details_url", "")
        if details_url:
            _validate_details_url(details_url, f"第 {row_number} 行课程详情链接")
        weekday = _weekday(values.get("weekday", ""), row_number)
        meeting_id = values.get("meeting_id", "") or _stable_meeting_id(
            course, weekday, start, end, values.get("room", "")
        )
        if meeting_id in seen_ids:
            raise ValueError(f"第 {row_number} 行：课程编号“{meeting_id}”重复。")
        seen_ids.add(meeting_id)
        weeks, parity = parse_week_selection(values.get("teaching_weeks", ""))
        meetings.append(
            ClassMeeting(
                course=course,
                weekday=weekday,
                start=start,
                end=end,
                room=values.get("room", ""),
                teaching_weeks=weeks,
                week_parity=parity,
                teacher=values.get("teacher", ""),
                details_url=details_url,
                meeting_id=meeting_id,
            )
        )
    if not meetings:
        raise ValueError("CSV 必须包含表头和至少一门课程。")
    return meetings


def _date(value: date | str, label: str) -> date:
    if isinstance(value, datetime):
        raise TypeError(f"{label} 必须是日期，不能包含时间。")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as error:
        raise ValueError(f"{label} 请使用 YYYY-MM-DD 格式。") from error


def _validate_meeting(meeting: ClassMeeting) -> None:
    if not meeting.course.strip():
        raise ValueError("课程名称不能为空。")
    if not 1 <= meeting.weekday <= 7:
        raise ValueError("星期请填写 1 到 7，星期一为 1。")
    if not _TIME.fullmatch(meeting.start) or not _TIME.fullmatch(meeting.end) or meeting.start >= meeting.end:
        raise ValueError("开始和结束时间须使用 24 小时制 HH:MM，且结束时间晚于开始时间。")
    if meeting.week_parity not in {None, "odd", "even"}:
        raise ValueError("单双周选择必须是 odd 或 even。")
    if meeting.details_url:
        _validate_details_url(meeting.details_url, "课程详情链接")


def _validate_details_url(value: str, label: str) -> None:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(character.isspace() for character in value):
        raise ValueError(f"{label}必须是有效的 HTTP 或 HTTPS 链接。")


def expand_timetable(
    meetings: Iterable[ClassMeeting],
    semester_start: date | str,
    semester_end: date | str,
    excluded_dates: Iterable[date | str] = (),
) -> list[CalendarEvent]:
    """Expand classes into inclusive semester dates, honoring odd/even weeks and exclusions.

    Teaching week 1 is the Monday-to-Sunday week containing semester_start.
    The date boundary remains inclusive even when week 1 starts before the term.
    """
    first, last = _date(semester_start, "semester_start"), _date(semester_end, "semester_end")
    if first > last:
        raise ValueError("学期开始日期不能晚于结束日期。")
    monday = first - timedelta(days=first.weekday())
    excluded = {_date(value, "excluded date") for value in excluded_dates}
    events: list[CalendarEvent] = []
    for meeting in meetings:
        _validate_meeting(meeting)
        current = first
        while current <= last:
            week = (current - monday).days // 7 + 1
            parity_matches = meeting.week_parity is None or week % 2 == (1 if meeting.week_parity == "odd" else 0)
            weeks_match = meeting.teaching_weeks is None or week in meeting.teaching_weeks
            if current.isoweekday() == meeting.weekday and current not in excluded and parity_matches and weeks_match:
                events.append(
                    CalendarEvent(
                        current,
                        meeting.start,
                        meeting.end,
                        meeting.course,
                        meeting.room,
                        meeting.teacher,
                        meeting.details_url,
                        meeting.meeting_id or _stable_meeting_id(
                            meeting.course, meeting.weekday, meeting.start, meeting.end, meeting.room
                        ),
                    )
                )
            current += timedelta(days=1)
    return sorted(events, key=lambda event: (event.date, event.start, event.end, event.course, event.room))


def find_overlaps(events: Iterable[CalendarEvent]) -> list[Overlap]:
    """Return same-day event pairs with intersecting half-open time intervals."""
    by_date: dict[date, list[CalendarEvent]] = defaultdict(list)
    for event in events:
        by_date[event.date].append(event)
    overlaps: list[Overlap] = []
    for day_events in by_date.values():
        ordered = sorted(day_events, key=lambda event: (event.start, event.end, event.course))
        for index, first in enumerate(ordered):
            for second in ordered[index + 1 :]:
                if second.start >= first.end:
                    break
                if second.end > first.start:
                    overlaps.append(Overlap(first, second))
    return overlaps


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\r\n", "\\n").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _fold(line: str) -> list[str]:
    result: list[str] = []
    current = ""
    byte_count = 0
    for character in line:
        size = len(character.encode("utf-8"))
        if byte_count + size > 75:
            result.append(current)
            current, byte_count = " ", 1
        current += character
        byte_count += size
    result.append(current)
    return result


def _offset(value: timedelta) -> str:
    total_minutes = int(value.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    return f"{sign}{hours:02d}{minutes:02d}"


def _transitions(zone: ZoneInfo, first_year: int, last_year: int) -> dict[tuple[str, timedelta, timedelta, str], list[datetime]]:
    """Find timezone offset changes and group them into RFC 5545 observances."""
    start = datetime(first_year, 1, 1, tzinfo=UTC)
    end = datetime(last_year + 1, 1, 1, tzinfo=UTC)
    step = timedelta(hours=6)
    previous = start
    previous_local = previous.astimezone(zone)
    found: dict[tuple[str, timedelta, timedelta, str], list[datetime]] = defaultdict(list)
    cursor = previous + step
    while cursor <= end:
        current_local = cursor.astimezone(zone)
        before = previous_local.utcoffset() or timedelta(0)
        after = current_local.utcoffset() or timedelta(0)
        if before != after:
            low, high = previous, cursor
            while (high - low) > timedelta(seconds=1):
                middle = low + (high - low) / 2
                if (middle.astimezone(zone).utcoffset() or timedelta(0)) == before:
                    low = middle
                else:
                    high = middle
            transition = high.replace(microsecond=0)
            after_local = transition.astimezone(zone)
            before_local = (transition - timedelta(seconds=1)).astimezone(zone)
            old_offset = before_local.utcoffset() or timedelta(0)
            new_offset = after_local.utcoffset() or timedelta(0)
            kind = "DAYLIGHT" if (after_local.dst() or timedelta(0)) else "STANDARD"
            name = after_local.tzname() or zone.key
            # DTSTART/RDATE are expressed in local time using the offset before the change.
            local_transition = (transition + old_offset).replace(tzinfo=None)
            found[(kind, old_offset, new_offset, name)].append(local_transition)
        previous, previous_local = cursor, current_local
        cursor += step
    return found


def build_ics(
    events: Iterable[CalendarEvent],
    time_zone: str,
    calendar_name: str = "个人课程表",
) -> str:
    """Serialize local wall times with an IANA VTIMEZONE definition for calendar apps."""
    try:
        zone = ZoneInfo(time_zone)
    except (KeyError, ValueError) as error:
        raise ValueError("时区请填写有效的 IANA 时区名称，例如 Asia/Shanghai。") from error
    items = list(events)
    years = [event.date.year for event in items]
    year_start, year_end = (min(years), max(years)) if years else (datetime.now().year, datetime.now().year)
    changes = _transitions(zone, year_start - 1, year_end + 1)
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nebula University//Class Timetable//EN",
        "CALSCALE:GREGORIAN", f"X-WR-CALNAME:{_escape(calendar_name)}", "BEGIN:VTIMEZONE",
        f"TZID:{_escape(time_zone)}", f"X-LIC-LOCATION:{_escape(time_zone)}",
    ]
    if changes:
        for (kind, before, after, name), dates in sorted(changes.items(), key=lambda item: item[1][0]):
            lines.extend([
                f"BEGIN:{kind}", f"DTSTART:{dates[0].strftime('%Y%m%dT%H%M%S')}",
                f"TZOFFSETFROM:{_offset(before)}", f"TZOFFSETTO:{_offset(after)}", f"TZNAME:{_escape(name)}",
            ])
            if len(dates) > 1:
                lines.append("RDATE:" + ",".join(value.strftime("%Y%m%dT%H%M%S") for value in dates[1:]))
            lines.append(f"END:{kind}")
    else:
        probe = datetime(year_start, 1, 1, tzinfo=zone)
        offset = probe.utcoffset() or timedelta(0)
        lines.extend([
            "BEGIN:STANDARD", "DTSTART:19700101T000000", f"TZOFFSETFROM:{_offset(offset)}",
            f"TZOFFSETTO:{_offset(offset)}", f"TZNAME:{_escape(probe.tzname() or time_zone)}", "END:STANDARD",
        ])
    lines.append("END:VTIMEZONE")
    seen_ids: set[str] = set()
    for event in items:
        meeting = ClassMeeting(
            event.course,
            event.date.isoweekday(),
            event.start,
            event.end,
            event.room,
            teacher=event.teacher,
            details_url=event.details_url,
            meeting_id=event.meeting_id,
        )
        _validate_meeting(meeting)
        start = datetime.combine(event.date, time.fromisoformat(event.start), tzinfo=zone)
        end = datetime.combine(event.date, time.fromisoformat(event.end), tzinfo=zone)
        meeting_id = event.meeting_id or _stable_meeting_id(
            event.course, event.date.isoweekday(), event.start, event.end, event.room
        )
        event_identity = f"{meeting_id}\0{event.date.isoformat()}"
        uid = _stable_hash(event_identity)
        if uid in seen_ids:
            raise ValueError(f"{event.date} 的课程编号“{meeting_id}”重复，无法生成唯一日历事件。")
        seen_ids.add(uid)
        lines.extend([
            "BEGIN:VEVENT", f"UID:{uid}@smart-campus-assistant", f"DTSTAMP:{now}",
            f"DTSTART;TZID={time_zone}:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND;TZID={time_zone}:{end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{_escape(event.course)}",
        ])
        if event.room:
            lines.append(f"LOCATION:{_escape(event.room)}")
        if event.teacher:
            lines.append(f"DESCRIPTION:{_escape(f'教师：{event.teacher}')}")
        if event.details_url:
            lines.append(f"URL:{event.details_url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(line for item in lines for line in _fold(item)) + "\r\n"
