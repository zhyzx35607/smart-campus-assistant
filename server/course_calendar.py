"""读取学生课表并生成可导入的学期日历。"""

from datetime import date, timedelta

from smart_campus_assistant.class_timetable.timetable import build_ics
from smart_campus_assistant.course_calendar_export import expand_course_events


def get_course_calendar(db, student_id):
    term = db.execute(
        """SELECT semester_name, start_date, end_date, time_zone
           FROM course_calendar_terms WHERE student_id = ?""",
        (student_id,),
    ).fetchone()
    if term is None:
        return None

    courses = db.execute(
        """SELECT s.id, s.weekday, s.kind, s.title, s.start, s.end, s.date,
                  c.building, c.name AS classroom,
                  COALESCE(p.teaching_weeks, '') AS teaching_weeks, p.week_parity,
                  CASE WHEN p.schedule_id IS NULL AND s.date IS NULL THEN 1 ELSE 0 END
                      AS weeks_required
           FROM schedule AS s
           JOIN classrooms AS c ON c.id = s.classroom_id
           LEFT JOIN course_week_patterns AS p ON p.schedule_id = s.id
           WHERE s.student_id = ? AND s.kind = 'course'
           ORDER BY s.weekday, s.start, s.id""",
        (student_id,),
    ).fetchall()
    adjustments = db.execute(
        """SELECT a.id, a.schedule_id, a.action, a.original_date, a.date,
                  COALESCE(a.title, s.title) AS title,
                  COALESCE(a.start, s.start) AS start, COALESCE(a.end, s.end) AS end,
                  COALESCE(a.building, c.building) AS building,
                  COALESCE(a.classroom, c.name) AS classroom, a.reason
           FROM course_schedule_adjustments AS a
           LEFT JOIN schedule AS s ON s.id = a.schedule_id
           LEFT JOIN classrooms AS c ON c.id = s.classroom_id
           WHERE a.student_id = ?
           ORDER BY a.original_date, a.date, a.id""",
        (student_id,),
    ).fetchall()
    return {
        "semester": {
            "name": term["semester_name"],
            "start": term["start_date"],
            "end": term["end_date"],
            "time_zone": term["time_zone"],
        },
        "courses": [dict(course) for course in courses],
        "adjustments": [dict(adjustment) for adjustment in adjustments],
    }


def get_snapshot_calendar(snapshot):
    options = snapshot.options
    first_monday = options.term_start - timedelta(days=options.term_start.weekday())
    teaching_period_end = first_monday + timedelta(days=options.teaching_weeks * 7 - 1)
    semester_end = min(options.term_end, teaching_period_end)
    courses = [
        {
            "id": meeting.id,
            "course": meeting.course,
            "weekday": meeting.weekday,
            "start": meeting.start,
            "end": meeting.end,
            "room": meeting.room,
            "teaching_weeks": meeting.weeks,
            "week_parity": meeting.parity,
        }
        for meeting in snapshot.meetings
    ]
    adjustments = [
        {
            **adjustment.model_dump(mode="json"),
            "original_date": adjustment.original_date.isoformat() if adjustment.original_date else None,
            "date": adjustment.date.isoformat(),
        }
        for adjustment in snapshot.adjustments
    ]
    adjustments.extend(
        {
            "schedule_id": meeting.id,
            "action": "cancel",
            "original_date": exclusion.date.isoformat(),
            "date": exclusion.date.isoformat(),
        }
        for exclusion in snapshot.exclusions
        for meeting in snapshot.meetings
    )
    return {
        "semester": {
            "start": options.term_start.isoformat(),
            "end": semester_end.isoformat(),
            "time_zone": options.time_zone,
        },
        "courses": courses,
        "adjustments": adjustments,
    }


def get_teaching_week_range(calendar, week):
    semester = calendar["semester"]
    semester_start = date.fromisoformat(semester["start"])
    semester_end = date.fromisoformat(semester["end"])
    first_monday = semester_start - timedelta(days=semester_start.weekday())
    last_week = (semester_end - first_monday).days // 7 + 1
    if week > last_week:
        raise ValueError("教学周超出当前学期范围。")
    week_start = first_monday + timedelta(weeks=week - 1)
    return week_start, week_start + timedelta(days=6)


def _validate_calendar_for_export(calendar):
    courses = calendar.get("courses", [])
    if not courses:
        raise ValueError("当前课表没有课程，暂无可导出的课程。")
    if any(not str(course.get("start") or "").strip() or not str(course.get("end") or "").strip() for course in courses):
        raise ValueError("课程缺少完整的上课时间，请补充开始时间和结束时间后再导出。")


def build_calendar_download(calendar, reminder_minutes, export_start=None, export_end=None):
    _validate_calendar_for_export(calendar)
    semester = calendar["semester"]
    events = expand_course_events(
        calendar["courses"],
        semester["start"],
        semester["end"],
        calendar["adjustments"],
    )
    if export_start is not None:
        events = [event for event in events if event.date >= export_start]
    if export_end is not None:
        events = [event for event in events if event.date <= export_end]
    if not events:
        raise ValueError("所选日期范围内没有可导出的课程。")
    content = build_ics(events, semester["time_zone"], "个人课表")
    if reminder_minutes not in {0, 10, 30}:
        raise ValueError("提醒时间仅支持不提醒、提前 10 分钟或提前 30 分钟。")
    if reminder_minutes:
        alarm = (
            "BEGIN:VALARM\r\n"
            "ACTION:DISPLAY\r\n"
            "DESCRIPTION:上课提醒\r\n"
            f"TRIGGER:-PT{reminder_minutes}M\r\n"
            "END:VALARM\r\n"
        )
        content = content.replace("END:VEVENT\r\n", alarm + "END:VEVENT\r\n")
    return content
