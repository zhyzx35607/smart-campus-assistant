"""按指定时间查询空闲教室，并排除学生课程和教室占用。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time

from smart_campus_assistant.course_calendar_export import expand_course_events


def _field(row: Mapping, *names: str, default=None):
    for name in names:
        value = row.get(name)
        if value is not None and value != "":
            return value
    return default


def _as_date(value: date | str) -> date:
    if isinstance(value, datetime):
        raise TypeError("查询日期必须是日期，不含时间。")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError("查询日期必须使用 YYYY-MM-DD。") from error


def _as_time(value: time | str, label: str) -> time:
    if isinstance(value, time):
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError(f"{label}必须是整分钟的本地时间。")
        return value
    try:
        parsed = time.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label}必须使用 HH:MM。") from error
    if parsed.tzinfo is not None or parsed.second or parsed.microsecond:
        raise ValueError(f"{label}必须是整分钟的本地时间。")
    return parsed


def _overlaps(row: Mapping, day: date, start: time, end: time) -> bool:
    row_date = _field(row, "date", "event_date", "class_date")
    if row_date is not None:
        if _as_date(row_date) != day:
            return False
    else:
        weekday = _field(row, "weekday", "day_of_week")
        if weekday is None:
            raise ValueError("课程记录必须包含 date 或 weekday。")
        try:
            if int(weekday) != day.isoweekday():
                return False
        except (TypeError, ValueError) as error:
            raise ValueError("课程 weekday 必须是 1 到 7。") from error

    course_start = _as_time(_field(row, "start", "start_time"), "课程开始时间")
    course_end = _as_time(_field(row, "end", "end_time"), "课程结束时间")
    if course_start >= course_end:
        raise ValueError("课程结束时间必须晚于开始时间。")
    return course_start < end and start < course_end


def _location(row: Mapping) -> str:
    location = _field(row, "location")
    if location:
        return str(location)
    building = _field(row, "building", "building_name")
    room = _field(row, "classroom_name", "classroom_number", "room_name", "classroom", "name", "room")
    if building and room:
        return f"{building} {room}"
    return str(room or building or "")


def _room_ids(row: Mapping, *, room_record: bool = False) -> set[str]:
    names = ("room_id", "classroom_id", "id") if room_record else ("room_id", "classroom_id")
    return {
        str(value)
        for value in (_field(row, *names),)
        if value is not None
    }


def _same_room(room: Mapping, booking: Mapping) -> bool:
    room_ids, booking_ids = _room_ids(room, room_record=True), _room_ids(booking)
    if room_ids and booking_ids:
        return bool(room_ids & booking_ids)
    room_location = _location(room).strip().casefold()
    booking_location = _location(booking).strip().casefold()
    return bool(room_location and booking_location and room_location == booking_location)


def _room_bookings(room_schedules: Iterable[Mapping] | Mapping, room: Mapping) -> list[Mapping]:
    nested = _field(room, "schedule", "schedules", "bookings") or ()
    if isinstance(room_schedules, Mapping):
        # Also accept {room_id: [meeting, ...]} for convenient in-memory callers.
        entries = [
            {**meeting, "room_id": room_id}
            for room_id, meetings in room_schedules.items()
            for meeting in meetings
        ]
    else:
        entries = list(room_schedules)
    return [*nested, *(entry for entry in entries if _same_room(room, entry))]


def find_available_rooms(
    rooms: Iterable[Mapping],
    user_courses: Iterable[Mapping],
    target_date: date | str,
    start: time | str,
    end: time | str,
    *,
    campus: str | None = None,
    room_type: str | None = None,
    min_capacity: int | None = None,
    room_schedules: Iterable[Mapping] | Mapping = (),
    semester_start: date | str | None = None,
    semester_end: date | str | None = None,
    adjustments: Iterable[Mapping] = (),
) -> list[dict]:
    """Return rooms free for the entire requested interval.

    Course records can be dated events or recurring rows with ``weekday``,
    ``start``, and ``end``. Supplying both semester dates applies the existing
    timetable expansion rules (teaching weeks, alternating weeks, and changes).
    ``room_schedules`` contains dated/weekly bookings with a room ID or location.
    ``min_capacity`` excludes rooms with missing or insufficient capacity when set.
    Intervals use half-open boundaries, so a class ending at 10:00 does not block
    a room requested from 10:00 onward.
    """
    day = _as_date(target_date)
    slot_start = _as_time(start, "查询开始时间")
    slot_end = _as_time(end, "查询结束时间")
    if slot_start >= slot_end:
        raise ValueError("查询结束时间必须晚于开始时间。")

    courses = list(user_courses)
    if (semester_start is None) != (semester_end is None):
        raise ValueError("semester_start 和 semester_end 必须同时提供。")
    if semester_start is not None:
        events = expand_course_events(courses, semester_start, semester_end, adjustments)
        if any(
            event.date == day
            and _as_time(event.start, "课程开始时间") < slot_end
            and slot_start < _as_time(event.end, "课程结束时间")
            for event in events
        ):
            return []
    elif any(
        _field(course, "kind", default="course") == "course"
        and _overlaps(course, day, slot_start, slot_end)
        for course in courses
    ):
        return []

    selected_campus = campus.strip().casefold() if campus else None
    selected_type = room_type.strip().casefold() if room_type else None
    available = []
    for source in rooms:
        room = dict(source)
        room_campus = _field(room, "campus", "campus_name")
        kind = _field(room, "room_type", "classroom_type", "type")
        if selected_campus and str(room_campus or "").strip().casefold() != selected_campus:
            continue
        if selected_type and str(kind or "").strip().casefold() != selected_type:
            continue
        if min_capacity is not None:
            try:
                room_capacity = int(_field(room, "capacity"))
            except (TypeError, ValueError):
                continue
            if room_capacity < min_capacity:
                continue
        if any(_overlaps(booking, day, slot_start, slot_end) for booking in _room_bookings(room_schedules, room)):
            continue
        room["location"] = _location(room)
        room["available_date"] = day.isoformat()
        room["available_from"] = slot_start.strftime("%H:%M")
        room["available_until"] = slot_end.strftime("%H:%M")
        available.append(room)
    return available
