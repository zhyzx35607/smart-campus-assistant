"""Build a combined calendar from saved classes and coursework deadlines."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta

from smart_campus_assistant.class_timetable.timetable import (
    ClassMeeting,
    _validate_meeting,
    build_ics,
)
from smart_campus_assistant.course_calendar_export import expand_course_events
from smart_campus_assistant.coursework_deadlines import resolve_timezone

from .course_calendar import get_course_calendar, get_snapshot_calendar
from .coursework_deadlines import _escape_ics, _fold_ics


def _date(value):
    if value is None or isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        raise ValueError("导出日期必须使用 YYYY-MM-DD。")
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError("导出日期必须使用 YYYY-MM-DD。") from error


def _within(day, first, last):
    return (first is None or day >= first) and (last is None or day <= last)


def _saved_calendar(db, student_id):
    calendar = get_course_calendar(db, student_id)
    if calendar is not None:
        return calendar
    rows = db.execute(
        """SELECT s.id, s.weekday, s.kind, s.title, s.start, s.end, s.date,
                  c.building, c.name AS classroom
           FROM schedule AS s
           LEFT JOIN classrooms AS c ON c.id = s.classroom_id
           WHERE s.student_id = ? AND s.kind = 'course'
           ORDER BY s.id""",
        (student_id,),
    ).fetchall()
    return {"semester": {"time_zone": "Asia/Shanghai"},
            "courses": [dict(row) for row in rows], "adjustments": []}


def _skipped(kind, item, reason):
    return {"kind": kind, "id": item.get("id"),
            "title": str(item.get("title") or item.get("course") or "未命名事项"),
            "reason": reason}


def _same_course(course, adjustment):
    target = adjustment.get("schedule_id")
    if target is None or target == "":
        target = adjustment.get("course_id")
    if target is not None:
        identifiers = (course.get("id"), course.get("schedule_id"), course.get("course_id"))
        return any(value is not None and str(value) == str(target) for value in identifiers)
    title = adjustment.get("title") or adjustment.get("course") or adjustment.get("course_name")
    return title == (course.get("title") or course.get("course") or course.get("course_name"))


def _description(item):
    values = [item.get("description"), item.get("notes"), item.get("reason")]
    values.extend(f"提交链接：{item[name]}" for name in ("submit_url", "url", "link") if item.get(name))
    return "\n".join(dict.fromkeys(
        str(value).replace("\r\n", "\n").replace("\r", "\n").strip()
        for value in values if value
    ))


def _course_entries(calendar, selections, first, last, skipped):
    semester = calendar["semester"]
    courses = [dict(item) for item in calendar.get("courses", [])]
    known_ids = {str(item.get("id")) for item in courses}
    if set(selections) - known_ids:
        raise ValueError("周次选择中包含不属于该课表的课程。")
    events = {}
    adjustments = calendar.get("adjustments", [])
    for course in courses:
        if course.get("kind", "course") != "course":
            continue
        selection = selections.get(str(course.get("id")))
        if selection is not None:
            if isinstance(selection, list):
                if len(selection) != len(set(selection)):
                    raise ValueError("指定教学周不能重复。")
                course.update(teaching_weeks=selection, week_parity=None)
            elif selection == "weekly":
                course.update(teaching_weeks=None, week_parity=None)
            elif selection in {"odd", "even"}:
                course.update(teaching_weeks=None, week_parity=selection)
            else:
                raise ValueError("请选择每周、单周、双周或指定教学周。")
        elif course.get("weeks_required"):
            skipped.append(_skipped("course", course, "缺少教学周设置，请先选择上课周次。"))
            continue
        if not course.get("start") or not course.get("end"):
            skipped.append(_skipped("course", course, "缺少课程开始或结束时间。"))
            continue
        term_start, term_end = semester.get("start"), semester.get("end")
        if not term_start or not term_end:
            if not course.get("date"):
                skipped.append(_skipped("course", course, "缺少学期日期，无法确定上课日期。"))
                continue
            term_start = term_end = course["date"]
        changes = [item for item in adjustments
                   if item.get("action") != "add" and _same_course(course, item)]
        try:
            expanded = expand_course_events([course], term_start, term_end, changes)
        except (TypeError, ValueError) as error:
            skipped.append(_skipped("course", course, f"课程日期或时间无效：{error}"))
            continue
        for event in expanded:
            if _within(event.date, first, last):
                try:
                    _validate_meeting(ClassMeeting(
                        event.course, event.date.isoweekday(), event.start, event.end, event.room
                    ))
                except (TypeError, ValueError) as error:
                    skipped.append(_skipped("course", course, f"课程日期或时间无效：{error}"))
                    continue
                notes = [_description(course)]
                notes.extend(_description(item) for item in changes
                             if item.get("action") == "move"
                             and str(item.get("date") or item.get("new_date")) == event.date.isoformat())
                notes.insert(0, events.get(event, ""))
                events[event] = "\n".join(dict.fromkeys(note for note in notes if note))
    for adjustment in adjustments:
        if adjustment.get("action") != "add":
            continue
        added_date = adjustment.get("date") or adjustment.get("new_date")
        term_start = semester.get("start") or added_date
        term_end = semester.get("end") or added_date
        try:
            expanded = expand_course_events([], term_start, term_end, [adjustment])
        except (TypeError, ValueError) as error:
            skipped.append(_skipped("course", adjustment, f"补课日期或时间无效：{error}"))
            continue
        for event in expanded:
            if _within(event.date, first, last):
                try:
                    _validate_meeting(ClassMeeting(
                        event.course, event.date.isoweekday(), event.start, event.end, event.room
                    ))
                except (TypeError, ValueError) as error:
                    skipped.append(_skipped("course", adjustment, f"补课日期或时间无效：{error}"))
                    continue
                notes = (events.get(event, ""), _description(adjustment))
                events[event] = "\n".join(dict.fromkeys(note for note in notes if note))
    return dict(sorted(events.items(), key=lambda item: (
        item[0].date, item[0].start, item[0].end, item[0].course, item[0].room
    )))


def _deadline(item, zone):
    value = item.get("due_at") or item.get("dueAt") or item.get("deadline") or item.get("due_date")
    if not value:
        raise ValueError("缺少作业截止日期或时间。")
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    deadline = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    if deadline.tzinfo is None or deadline.utcoffset() is None:
        deadline = deadline.replace(tzinfo=zone)
        if deadline.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != deadline.replace(tzinfo=None):
            raise ValueError("截止时间在所选时区不存在。")
    return deadline


def _serialize(lines):
    return "\r\n".join(_fold_ics(line) for line in lines) + "\r\n"


def _alarm(minutes, title):
    if not minutes:
        return []
    return ["BEGIN:VALARM", f"TRIGGER:-PT{minutes}M", "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape_ics(title)}", "END:VALARM"]


def _coursework_entries(db, student_id, supplied, zone, first, last, minutes, skipped):
    rows = db.execute(
        "SELECT * FROM coursework_deadlines WHERE student_id = ? ORDER BY due_at, id",
        (student_id,),
    ).fetchall()
    items = {}
    for item in [*(dict(row) for row in rows), *(supplied or [])]:
        item = dict(item)
        identifier = item.get("id")
        key = ("id", str(identifier)) if identifier is not None else ("anonymous", len(items))
        items[key] = item
    events = []
    all_day_count = 0
    anonymous_seen = set()
    stamped = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for item in items.values():
        if item.get("kind") == "exam" or item.get("type") == "exam":
            continue
        try:
            deadline = _deadline(item, zone)
            timed = isinstance(deadline, datetime)
            day = deadline.astimezone(zone).date() if timed else deadline
            if not timed and day == date.max:
                raise ValueError("截止日期超出全天日程支持的范围。")
        except (TypeError, ValueError, OverflowError) as error:
            skipped.append(_skipped("coursework", item, f"作业截止日期或时间无效：{error}"))
            continue
        if not _within(day, first, last):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            skipped.append(_skipped("coursework", item, "缺少作业标题。"))
            continue
        identifier = item.get("id")
        identity = [str(student_id), "id", str(identifier)]
        if identifier is None:
            normalized_deadline = deadline.astimezone(UTC) if timed else deadline
            identity = [str(student_id), "anonymous", title, str(item.get("course") or ""),
                        normalized_deadline.isoformat(), _description(item)]
            anonymous_key = json.dumps(identity, ensure_ascii=False)
            if anonymous_key in anonymous_seen:
                continue
            anonymous_seen.add(anonymous_key)
        uid = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        lines = ["BEGIN:VEVENT", f"UID:coursework-{uid}@nebula-campus",
                 f"DTSTAMP:{stamped}"]
        if timed:
            lines.append(f"DTSTART:{deadline.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}")
        else:
            lines.append(f"DTSTART;VALUE=DATE:{day.isoformat().replace('-', '')}")
            next_day = day + timedelta(days=1)
            lines.append(f"DTEND;VALUE=DATE:{next_day.isoformat().replace('-', '')}")
            all_day_count += 1
        lines.append(f"SUMMARY:{_escape_ics('作业截止：' + title)}")
        description = []
        if item.get("course"):
            description.append(f"课程：{item['course']}")
        notes = _description(item)
        if notes:
            description.append(notes)
        if not timed:
            description.append("截止日期未提供具体时间，按全天事项导出。")
        if description:
            lines.append(f"DESCRIPTION:{_escape_ics(chr(10).join(description))}")
        if timed:
            lines.extend(_alarm(minutes, "课程作业即将截止：" + title))
        lines.append("END:VEVENT")
        events.append((day, title, _serialize(lines)))
    events.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[2] for item in events], all_day_count


def prepare_calendar_export(
    db, student_id, *, kind="all", export_start=None, export_end=None,
    reminder_minutes=0, week_selections=None, timetable_snapshot=None, coursework=None,
):
    """Return ICS content and an exact preview of selected exportable records.

    Date bounds include both local dates in the semester timezone. Local coursework
    snapshots supplement saved rows and replace rows with the same identifier.
    """
    if kind == "courses":
        kind = "course"
    if kind not in {"all", "course", "coursework"}:
        raise ValueError("请选择课程、作业或全部日程。")
    if reminder_minutes not in {0, 10, 30}:
        raise ValueError("提醒时间仅支持不提醒、提前 10 分钟或提前 30 分钟。")
    first, last = _date(export_start), _date(export_end)
    if first is not None and last is not None and first > last:
        raise ValueError("导出开始日期不能晚于结束日期。")
    if timetable_snapshot is None:
        calendar = _saved_calendar(db, student_id)
    elif isinstance(timetable_snapshot, Mapping):
        calendar = timetable_snapshot
    else:
        calendar = get_snapshot_calendar(timetable_snapshot)
    time_zone = calendar["semester"].get("time_zone", "Asia/Shanghai")
    zone = resolve_timezone(time_zone)
    skipped = []
    courses = {}
    if kind in {"all", "course"}:
        courses = _course_entries(calendar, week_selections or {}, first, last, skipped)
    content = build_ics(courses, time_zone, "课程与作业日历")
    course_details = iter(courses.items())
    current_course = None
    lines = []
    unfolded = content.replace("\r\n ", "").replace("\r\n\t", "")
    for line in unfolded.removesuffix("\r\n").split("\r\n"):
        if line == "BEGIN:VEVENT":
            current_course = next(course_details)
        elif current_course is not None and line.startswith("UID:"):
            identity = json.dumps([str(student_id), time_zone, line[4:]], ensure_ascii=False)
            uid = hashlib.sha256(identity.encode()).hexdigest()
            line = f"UID:course-{uid}@nebula-campus"
        elif line == "END:VEVENT":
            event, description = current_course
            if description:
                lines.append(f"DESCRIPTION:{_escape_ics(description)}")
            lines.extend(_alarm(reminder_minutes, "上课提醒：" + event.course))
            current_course = None
        lines.append(line)
    content = _serialize(lines)
    deadlines, all_day_count = [], 0
    if kind in {"all", "coursework"}:
        deadlines, all_day_count = _coursework_entries(
            db, student_id, coursework, zone, first, last, reminder_minutes, skipped
        )
    content = content.removesuffix("END:VCALENDAR\r\n") + "".join(deadlines) + "END:VCALENDAR\r\n"
    return {
        "content": content,
        "filename": "campus-calendar.ics",
        "preview": {
            "total": len(courses) + len(deadlines),
            "course_count": len(courses),
            "coursework_count": len(deadlines),
            "all_day_count": all_day_count,
            "skipped_count": len(skipped),
            "skipped": skipped,
            "time_zone": time_zone,
            "export_start": first.isoformat() if first is not None else None,
            "export_end": last.isoformat() if last is not None else None,
        },
    }
