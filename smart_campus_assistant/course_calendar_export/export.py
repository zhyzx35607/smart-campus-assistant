"""将已有课表和调课记录展开为手机日历可导入的 ICS 文件。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time

from smart_campus_assistant.class_timetable.timetable import (
    CalendarEvent,
    ClassMeeting,
    build_ics,
    expand_timetable,
    parse_week_selection,
)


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
        return value.strftime("%H:%M")
    return str(value or "")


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


def _meeting(row: Mapping) -> ClassMeeting:
    weeks, parity = _week_selection(row)
    try:
        weekday = int(row["weekday"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("每条重复课程都必须包含 1 到 7 的 weekday。") from error
    return ClassMeeting(
        course=_course_name(row),
        weekday=weekday,
        start=_as_time(row.get("start"), "课程开始时间"),
        end=_as_time(row.get("end"), "课程结束时间"),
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
        if action == "add" and (
            _field(adjustment, "start") is None or _field(adjustment, "end") is None
        ):
            raise ValueError("补课记录需要填写开始和结束时间。")


def expand_course_events(
    courses: Iterable[Mapping],
    semester_start: date | str,
    semester_end: date | str,
    adjustments: Iterable[Mapping] = (),
) -> list[CalendarEvent]:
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

    for course in source_courses:
        if _field(course, "kind", default="course") != "course":
            continue
        explicit_date = course.get("date")
        if explicit_date:
            day = _as_date(explicit_date, "课程日期")
            if first <= day <= last:
                matched = [item for item in exceptions if _matches_adjustment(course, day, item)]
                if not matched:
                    events.append(_event(course, day))
                for item in matched:
                    if _field(item, "action") == "move":
                        moved = _moved_event(course, item, first, last)
                        if moved is not None:
                            events.append(moved)
            continue

        recurring = expand_timetable([_meeting(course)], first, last)
        for occurrence in recurring:
            matched = [
                item for item in exceptions if _matches_adjustment(course, occurrence.date, item)
            ]
            if not matched:
                events.append(occurrence)
                continue
            for item in matched:
                if _field(item, "action") == "move":
                    moved = _moved_event(course, item, first, last)
                    if moved is not None:
                        events.append(moved)
                elif _field(item, "action") != "cancel":
                    raise ValueError("调课 action 必须是 cancel 或 move。")

    for item in exceptions:
        action = _field(item, "action")
        if action == "add":
            day = _as_date(_field(item, "date", "new_date"), "补课日期")
            if first <= day <= last:
                events.append(_event(item, day))
    unique_events = dict.fromkeys(events)
    return sorted(unique_events, key=lambda event: (event.date, event.start, event.end, event.course, event.room))


def expand_course_events_with_skips(
    courses: Iterable[Mapping],
    semester_start: date | str | None,
    semester_end: date | str | None,
    adjustments: Iterable[Mapping] = (),
) -> tuple[list[CalendarEvent], list[dict[str, str]]]:
    """Expand valid records and report incomplete courses or adjustments separately."""
    source_courses = [_record(course) for course in courses]
    exceptions = [_record(adjustment) for adjustment in adjustments]
    skipped: list[dict[str, str]] = []

    def skipped_record(record: Mapping, reason: str) -> dict[str, str]:
        name = _field(record, "title", "course", "course_name", default="未命名课程")
        record_reason = _field(record, "reason")
        if record_reason:
            reason = f"{reason}（记录说明：{record_reason}）"
        return {"course": str(name), "reason": reason}

    valid_adjustments = []
    for adjustment in exceptions:
        try:
            _validate_adjustments([adjustment])
        except (TypeError, ValueError) as error:
            skipped.append(skipped_record(adjustment, f"调课记录不完整，已跳过：{error}"))
        else:
            valid_adjustments.append(adjustment)

    if semester_start is None or semester_end is None:
        skipped.extend(
            skipped_record(course, "缺少学期开始或结束日期，无法确定课程日期。")
            for course in source_courses
            if _field(course, "kind", default="course") == "course"
        )
        skipped.extend(
            skipped_record(adjustment, "缺少学期开始或结束日期，无法确定补课日期。")
            for adjustment in valid_adjustments
            if _field(adjustment, "action") == "add"
        )
        return [], skipped

    first = _as_date(semester_start, "学期开始日期")
    last = _as_date(semester_end, "学期结束日期")
    if first > last:
        raise ValueError("学期开始日期不能晚于结束日期。")

    regular_adjustments = [item for item in valid_adjustments if _field(item, "action") != "add"]
    additional_adjustments = [item for item in valid_adjustments if _field(item, "action") == "add"]
    events: list[CalendarEvent] = []

    for course in source_courses:
        if _field(course, "kind", default="course") != "course":
            continue
        explicit_date = _field(course, "date")
        if explicit_date is None and course.get("weeks_required"):
            skipped.append(skipped_record(course, "缺少教学周设置，无法确定课程日期。"))
            continue
        if explicit_date is None and _field(course, "weekday") is None:
            skipped.append(skipped_record(course, "缺少课程星期或指定日期，无法确定课程日期。"))
            continue
        if _field(course, "start") is None or _field(course, "end") is None:
            skipped.append(skipped_record(course, "缺少课程开始或结束时间，无法确定课程时间。"))
            continue
        try:
            events.extend(expand_course_events([course], first, last, regular_adjustments))
        except (KeyError, TypeError, ValueError) as error:
            skipped.append(skipped_record(course, f"课程信息不完整，已跳过：{error}"))

    for adjustment in additional_adjustments:
        try:
            events.extend(expand_course_events([], first, last, [adjustment]))
        except (KeyError, TypeError, ValueError) as error:
            skipped.append(skipped_record(adjustment, f"补课记录不完整，已跳过：{error}"))

    unique_events = dict.fromkeys(events)
    ordered = sorted(unique_events, key=lambda event: (event.date, event.start, event.end, event.course, event.room))
    return ordered, skipped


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
    events = expand_course_events(courses, semester_start, semester_end, adjustments)
    content = build_ics(events, time_zone, calendar_name)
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
