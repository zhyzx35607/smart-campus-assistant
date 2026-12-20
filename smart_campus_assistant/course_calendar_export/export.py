"""将已有课表和调课记录展开为手机日历可导入的 ICS 文件。"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time

from smart_campus_assistant.class_timetable.timetable import (
    CalendarEvent,
    ClassMeeting,
    build_ics,
    expand_timetable,
    parse_week_selection,
)

_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _record(row) -> Mapping:
    if isinstance(row, Mapping):
        return row
    if hasattr(row, "keys"):
        keys = row.keys()
        return {key: row[key] for key in keys}
    return vars(row)


def _field(row: Mapping, *names: str, default=None):
    for name in names:
        value = row.get(name)
        if value is not None and value != "":
            return value
    return default


def _as_date(value: date | str, label: str) -> date:
    if isinstance(value, datetime):
        raise TypeError(f"{label} 必须是日期，不含时间。")
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} 必须使用 YYYY-MM-DD。") from error


def _as_time(value: time | str | None, label: str) -> str:
    if isinstance(value, time):
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError(f"{label} 必须是整分钟的本地时间。")
        value = value.strftime("%H:%M")
    if not isinstance(value, str) or not _TIME.fullmatch(value):
        raise ValueError(f"{label} 必须使用 HH:MM。")
    return value


def _week_selection(row: Mapping) -> tuple[frozenset[int] | None, str | None]:
    weeks = _field(row, "teaching_weeks", "weeks", "week_selection")
    parity = _field(row, "week_parity", "week_pattern", "week_type")
    if isinstance(weeks, (list, tuple, set, frozenset)):
        selected = frozenset(int(week) for week in weeks)
        if any(week < 1 for week in selected):
            raise ValueError("指定教学周必须是正整数。")
    elif weeks is None:
        selected = None
    else:
        weeks_value = str(weeks).strip().casefold()
        if weeks_value in {"odd", "even", "单周", "双周"}:
            parity = weeks_value
            selected = None
        else:
            selected, parsed_parity = parse_week_selection(weeks_value)
            parity = parity or parsed_parity

    if parity is not None:
        normalized = str(parity).strip().casefold()
        parity = {"单周": "odd", "单双周": None, "双周": "even", "single": "odd", "double": "even"}.get(
            normalized, normalized
        )
    if parity not in {None, "odd", "even"}:
        raise ValueError("week_parity 必须是 odd 或 even。")
    return selected, parity


def _location(row: Mapping) -> str:
    location = _field(row, "location")
    if location:
        return str(location)
    building = _field(row, "building")
    classroom = _field(row, "classroom_name", "classroom_number", "room_name")
    classroom = classroom or _field(row, "classroom")
    if building and classroom:
        return f"{building} {classroom}"
    return str(classroom or building or _field(row, "room", "classroom_id", default=""))


def _course_name(row: Mapping) -> str:
    title = _field(row, "title", "course", "course_name")
    if not title:
        raise ValueError("每条课程记录都必须包含课程名称。")
    return str(title)


def _teacher_name(row: Mapping) -> str:
    teacher = _field(row, "teacher", "teacher_name", "teacherName", "instructor", "instructor_name")
    if isinstance(teacher, (list, tuple, set, frozenset)):
        return "、".join(str(name).strip() for name in teacher if str(name).strip())
    return str(teacher or "").strip()


def _escape_ics_value(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_ics_line(line: str) -> list[str]:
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


def _add_teacher_descriptions(
    content: str,
    events: list[CalendarEvent],
    teachers_by_event: Mapping[CalendarEvent, tuple[str, ...]],
) -> str:
    if not teachers_by_event:
        return content
    sections = content.split("BEGIN:VEVENT\r\n")
    updated_sections = [sections[0]]
    for event, section in zip(events, sections[1:]):
        body, marker, remainder = section.partition("END:VEVENT\r\n")
        teachers = teachers_by_event.get(event, ())
        if teachers and marker:
            description = _escape_ics_value("任课教师：" + "、".join(teachers))
            body += "".join(f"{line}\r\n" for line in _fold_ics_line(f"DESCRIPTION:{description}"))
        updated_sections.append(body + marker + remainder)
    updated_sections.extend(sections[len(events) + 1 :])
    return "BEGIN:VEVENT\r\n".join(updated_sections)


def _meeting(row: Mapping) -> ClassMeeting:
    weeks, parity = _week_selection(row)
    try:
        weekday = int(row["weekday"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("每条重复课程都必须包含 1 到 7 的 weekday。") from error
    start = _as_time(row.get("start"), "课程开始时间")
    end = _as_time(row.get("end"), "课程结束时间")
    if start >= end:
        raise ValueError("课程开始时间必须早于结束时间。")
    return ClassMeeting(
        course=_course_name(row),
        weekday=weekday,
        start=start,
        end=end,
        room=_location(row),
        teaching_weeks=weeks,
        week_parity=parity,
    )


def _same_course(course: Mapping, adjustment: Mapping) -> bool:
    adjustment_id = _field(adjustment, "schedule_id", "course_id")
    course_ids = {_field(course, "id"), _field(course, "schedule_id"), _field(course, "course_id")}
    if adjustment_id is not None:
        return any(course_id is not None and str(course_id) == str(adjustment_id) for course_id in course_ids)
    adjustment_name = _field(adjustment, "title", "course", "course_name")
    return adjustment_name is not None and str(adjustment_name) == _course_name(course)


def _event(row: Mapping, event_date: date | str | None = None) -> CalendarEvent:
    day = _as_date(event_date or row.get("date"), "课程日期")
    title = _course_name(row)
    meeting = _meeting({**row, "weekday": day.isoweekday()})
    return CalendarEvent(day, meeting.start, meeting.end, title, meeting.room)


def _matches_adjustment(course: Mapping, day: date, adjustment: Mapping) -> bool:
    original_date = _field(adjustment, "original_date", "from_date")
    if original_date is None or _as_date(original_date, "调课原日期") != day:
        return False
    return _same_course(course, adjustment)


def _moved_event(course: Mapping, adjustment: Mapping, semester_start: date, semester_end: date):
    new_day = _as_date(_field(adjustment, "date", "new_date"), "调课日期")
    if not semester_start <= new_day <= semester_end:
        return None
    replacement = {
        **course,
        "title": _field(adjustment, "title", "course", default=_course_name(course)),
        "start": _field(adjustment, "start", default=course["start"]),
        "end": _field(adjustment, "end", default=course["end"]),
    }
    if any(
        _field(adjustment, name) is not None
        for name in (
            "location",
            "room",
            "building",
            "classroom",
            "classroom_name",
            "classroom_number",
            "room_name",
            "classroom_id",
        )
    ):
        replacement["location"] = _location(adjustment)
    else:
        replacement["location"] = _location(course)
    return _event(replacement, new_day)


def _validate_adjustments(adjustments: Iterable[Mapping]) -> None:
    for adjustment in adjustments:
        action = _field(adjustment, "action")
        if action not in {"cancel", "move", "add"}:
            raise ValueError("调课 action 必须是 cancel、move 或 add。")
        if action in {"cancel", "move"}:
            original_date = _field(adjustment, "original_date", "from_date")
            if original_date is None:
                raise ValueError("停课或调课记录需要填写原上课日期。")
            _as_date(original_date, "调课原日期")
            if _field(adjustment, "schedule_id", "course_id", "title", "course", "course_name") is None:
                raise ValueError("停课或调课记录需要包含课程标识。")
        if action in {"move", "add"}:
            new_date = _field(adjustment, "date", "new_date")
            if new_date is None:
                raise ValueError("调课或补课记录需要填写上课日期。")
            _as_date(new_date, "调课日期" if action == "move" else "补课日期")


def _expand_course_events_with_teachers(
    courses: Iterable[Mapping],
    semester_start: date | str,
    semester_end: date | str,
    adjustments: Iterable[Mapping] = (),
) -> tuple[list[CalendarEvent], dict[CalendarEvent, tuple[str, ...]]]:
    """按真实教学周展开课程，并应用停课、调课和补课记录。

    一周从包含学期起始日的周一开始编号。调课 action 支持 cancel、move、add。
    move 记录需包含 original_date 和新 date，add 记录需包含 date。
    """
    first = _as_date(semester_start, "学期开始日期")
    last = _as_date(semester_end, "学期结束日期")
    if first > last:
        raise ValueError("学期开始日期不能晚于结束日期。")
    source_courses = [_record(course) for course in courses]
    exceptions = [_record(adjustment) for adjustment in adjustments]
    _validate_adjustments(exceptions)
    events: list[CalendarEvent] = []
    teachers_by_event: dict[CalendarEvent, list[str]] = {}

    def append_event(event: CalendarEvent, row: Mapping, fallback: Mapping | None = None) -> None:
        events.append(event)
        teacher = _teacher_name(row) or (_teacher_name(fallback) if fallback is not None else "")
        if teacher:
            teachers = teachers_by_event.setdefault(event, [])
            if teacher not in teachers:
                teachers.append(teacher)

    for course in source_courses:
        if _field(course, "kind", default="course") != "course":
            continue
        explicit_date = course.get("date")
        if explicit_date:
            day = _as_date(explicit_date, "课程日期")
            if first <= day <= last:
                matched = [item for item in exceptions if _matches_adjustment(course, day, item)]
                if not matched:
                    append_event(_event(course, day), course)
                for item in matched:
                    if _field(item, "action") == "move":
                        moved = _moved_event(course, item, first, last)
                        if moved is not None:
                            append_event(moved, item, course)
            continue

        recurring = expand_timetable([_meeting(course)], first, last)
        for occurrence in recurring:
            matched = [
                item for item in exceptions if _matches_adjustment(course, occurrence.date, item)
            ]
            if not matched:
                append_event(occurrence, course)
                continue
            for item in matched:
                if _field(item, "action") == "move":
                    moved = _moved_event(course, item, first, last)
                    if moved is not None:
                        append_event(moved, item, course)
                elif _field(item, "action") != "cancel":
                    raise ValueError("调课 action 必须是 cancel 或 move。")

    for item in exceptions:
        action = _field(item, "action")
        if action == "add":
            day = _as_date(_field(item, "date", "new_date"), "补课日期")
            if first <= day <= last:
                append_event(_event(item, day), item)
    unique_events = dict.fromkeys(events)
    ordered_events = sorted(
        unique_events,
        key=lambda event: (event.date, event.start, event.end, event.course, event.room),
    )
    unique_teachers = {
        event: tuple(teachers)
        for event, teachers in teachers_by_event.items()
        if event in unique_events and teachers
    }
    return ordered_events, unique_teachers


def expand_course_events(
    courses: Iterable[Mapping],
    semester_start: date | str,
    semester_end: date | str,
    adjustments: Iterable[Mapping] = (),
) -> list[CalendarEvent]:
    """按真实教学周展开课程，并应用停课、调课和补课记录。"""
    events, _ = _expand_course_events_with_teachers(courses, semester_start, semester_end, adjustments)
    return events


def build_course_calendar_ics(
    courses: Iterable[Mapping],
    semester_start: date | str,
    semester_end: date | str,
    *,
    time_zone: str = "Asia/Shanghai",
    alert_minutes: int = 0,
    adjustments: Iterable[Mapping] = (),
    calendar_name: str = "个人课表",
) -> str:
    """生成含时区和可选课前提醒的课程 ICS 文本。"""
    if alert_minutes not in {0, 10, 30}:
        raise ValueError("提醒时间仅支持不提醒、提前 10 分钟或提前 30 分钟。")
    events, teachers_by_event = _expand_course_events_with_teachers(
        courses,
        semester_start,
        semester_end,
        adjustments,
    )
    content = build_ics(events, time_zone, calendar_name)
    content = _add_teacher_descriptions(content, events, teachers_by_event)
    if alert_minutes:
        alarm = (
            "BEGIN:VALARM\r\n"
            "ACTION:DISPLAY\r\n"
            "DESCRIPTION:上课提醒\r\n"
            f"TRIGGER:-PT{alert_minutes}M\r\n"
            "END:VALARM\r\n"
        )
        content = content.replace("END:VEVENT\r\n", alarm + "END:VEVENT\r\n")
    return content
