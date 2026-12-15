"""Core semester timetable import, expansion, overlap, and ICS functions."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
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


@dataclass(frozen=True)
class CalendarEvent:
    """A class meeting on an actual date within the semester."""

    date: date
    start: str
    end: str
    course: str
    room: str = ""
    uid: str | None = None
    description: str = ""
    url: str = ""
    all_day: bool = False
    end_date: date | None = None


@dataclass(frozen=True)
class Overlap:
    """Two classes whose time intervals intersect on the same date."""

    first: CalendarEvent
    second: CalendarEvent


_FIELDS = {"course", "weekday", "start", "end", "room", "teaching_weeks"}
_REQUIRED = {"course", "weekday", "start", "end", "room"}
_DEFAULT_COLUMNS = {field: field for field in _FIELDS}
_DEFAULT_COLUMNS["teaching_weeks"] = "Teaching Weeks"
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


def parse_week_selection(value: str) -> tuple[frozenset[int] | None, str | None]:
    """Parse explicit weekly, numeric-range, or alternating-week selections."""
    value = value.strip().casefold()
    if not value:
        raise ValueError("Teaching weeks are required; use weekly, odd/even, or week numbers.")
    if value in {"weekly", "every week", "each week", "all weeks", "每周"}:
        return None, None
    if value in {"odd", "even"}:
        return None, value
    weeks: set[int] = set()
    for part in re.split(r"[,;]", value):
        match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
        if not match:
            raise ValueError("Teaching weeks must be a range such as 1-4;7, or odd/even.")
        first = int(match.group(1))
        last = int(match.group(2) or first)
        if first < 1 or last < first:
            raise ValueError("Teaching week ranges must use positive ascending week numbers.")
        weeks.update(range(first, last + 1))
    return frozenset(weeks), None


def _weekday(value: str, row_number: int) -> int:
    normalized = value.strip().casefold()
    if normalized in _DAY_NAMES:
        return _DAY_NAMES[normalized]
    try:
        day = int(normalized)
    except ValueError as error:
        raise ValueError(f"Row {row_number}: weekday must be a day name or 1 to 7 (Monday first).") from error
    if not 1 <= day <= 7:
        raise ValueError(f"Row {row_number}: weekday must be a day name or 1 to 7 (Monday first).")
    return day


def parse_timetable_csv(source: str, columns: Mapping[str, str] | None = None) -> list[ClassMeeting]:
    """Parse CSV with an optional semantic-field to header mapping."""
    selected = {**_DEFAULT_COLUMNS, **(columns or {})}
    unknown = set(selected) - _FIELDS
    if unknown:
        raise ValueError(f"Unknown timetable field mapping: {min(unknown)}.")
    if not _REQUIRED.issubset(selected):
        raise ValueError("Map course, weekday, start, end, and room columns.")

    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV needs a header row and at least one class.")
    headers = {name.strip().casefold(): name for name in reader.fieldnames if name}
    resolved: dict[str, str] = {}
    for field, header_name in selected.items():
        header = headers.get(header_name.strip().casefold())
        if header is None and field == "teaching_weeks" and header_name == "Teaching Weeks":
            header = headers.get("teaching_weeks")
        if header is None and field in _REQUIRED:
            raise ValueError(f"CSV is missing the mapped {field} column '{header_name}'.")
        if header is not None:
            resolved[field] = header

    meetings: list[ClassMeeting] = []
    for row_number, row in enumerate(reader, 2):
        values = {field: (row.get(header) or "").strip() for field, header in resolved.items()}
        if not any(values.values()):
            continue
        course, start, end = values.get("course", ""), values.get("start", ""), values.get("end", "")
        if not course:
            raise ValueError(f"Row {row_number}: course is required.")
        if not _TIME.fullmatch(start) or not _TIME.fullmatch(end) or start >= end:
            raise ValueError(f"Row {row_number}: start and end must be valid HH:MM times, with end later.")
        weeks, parity = parse_week_selection(values.get("teaching_weeks", ""))
        meetings.append(
            ClassMeeting(
                course=course,
                weekday=_weekday(values.get("weekday", ""), row_number),
                start=start,
                end=end,
                room=values.get("room", ""),
                teaching_weeks=weeks,
                week_parity=parity,
            )
        )
    if not meetings:
        raise ValueError("CSV needs a header row and at least one class.")
    return meetings


def _date(value: date | str, label: str) -> date:
    if isinstance(value, datetime):
        raise TypeError(f"{label} must be a date without a time.")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as error:
        raise ValueError(f"{label} must use YYYY-MM-DD.") from error


def _validate_meeting(meeting: ClassMeeting, allow_overnight: bool = False) -> None:
    if not meeting.course.strip():
        raise ValueError("course is required.")
    if not 1 <= meeting.weekday <= 7:
        raise ValueError("weekday must be 1 to 7, with Monday as 1.")
    if not _TIME.fullmatch(meeting.start) or not _TIME.fullmatch(meeting.end):
        raise ValueError("start and end must be valid 24-hour HH:MM times, with end later.")
    if meeting.start == meeting.end or (meeting.start > meeting.end and not allow_overnight):
        raise ValueError("start and end must be valid 24-hour HH:MM times, with end later.")
    if meeting.week_parity not in {None, "odd", "even"}:
        raise ValueError("week_parity must be odd or even.")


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
        raise ValueError("semester_start must be on or before semester_end.")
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
                events.append(CalendarEvent(current, meeting.start, meeting.end, meeting.course, meeting.room))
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
    normalized = value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
    return normalized.replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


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
    calendar_name: str = "Class timetable",
) -> str:
    """Serialize local wall times with an IANA VTIMEZONE definition for calendar apps."""
    zone = ZoneInfo(time_zone)
    items = list(events)
    years = [event.date.year for event in items]
    years.extend(event.end_date.year for event in items if event.end_date is not None)
    year_start, year_end = (min(years), max(years)) if years else (datetime.now().year, datetime.now().year)
    changes = _transitions(zone, year_start - 1, year_end + 1)
    now = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nebula University//Class Timetable//EN",
        "CALSCALE:GREGORIAN", f"X-WR-CALNAME:{_escape(calendar_name)}",
        f"X-WR-TIMEZONE:{_escape(time_zone)}", "BEGIN:VTIMEZONE",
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
    for event in items:
        if event.all_day:
            start_line = f"DTSTART;VALUE=DATE:{event.date:%Y%m%d}"
            end_line = f"DTEND;VALUE=DATE:{event.date + timedelta(days=1):%Y%m%d}"
        else:
            meeting = ClassMeeting(event.course, event.date.isoweekday(), event.start, event.end, event.room)
            end_date = event.end_date or event.date
            if end_date < event.date:
                raise ValueError("end_date must be on or after date.")
            _validate_meeting(meeting, allow_overnight=end_date > event.date)
            start = datetime.combine(event.date, time.fromisoformat(event.start), tzinfo=zone)
            end = datetime.combine(end_date, time.fromisoformat(event.end), tzinfo=zone)
            start_line = f"DTSTART;TZID={time_zone}:{start.strftime('%Y%m%dT%H%M%S')}"
            end_line = f"DTEND;TZID={time_zone}:{end.strftime('%Y%m%dT%H%M%S')}"
        key = f"{event.date.isoformat()}\0{event.start}\0{event.end}\0{event.course}\0{event.room}"
        uid = event.uid or f"{hashlib.sha256(key.encode('utf-8')).hexdigest()}@smart-campus-assistant"
        lines.extend([
            "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{now}",
            start_line,
            end_line,
            f"SUMMARY:{_escape(event.course)}",
        ])
        if event.room:
            lines.append(f"LOCATION:{_escape(event.room)}")
        if event.description:
            lines.append(f"DESCRIPTION:{_escape(event.description)}")
        if event.url:
            lines.append(f"URL:{event.url}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(line for item in lines for line in _fold(item)) + "\r\n"
