"""Prepare real timetable and room records for the self-study room finder API."""

from smart_campus_assistant.course_calendar_export import expand_course_events
from smart_campus_assistant.room_finder import find_available_rooms

from .course_calendar import get_course_calendar


def _event_overlaps(event, target_date, start, end):
    return event.date == target_date and event.start < end and start < event.end


def _location_key(value):
    return " ".join(str(value or "").casefold().split())


def search_room_finder(db, args):
    """Return free classrooms and any personal classes blocking the request."""
    day = args.date.isoformat()
    all_rooms = [dict(row) for row in db.execute("SELECT * FROM classrooms ORDER BY id")]
    candidates = [
        room for room in all_rooms
        if args.building is None or room["building"] == args.building
    ]
    room_by_location = {
        _location_key(f"{room['building']} {room['name']}"): room["id"] for room in all_rooms
    }

    calendar = get_course_calendar(db, args.student_id)
    if calendar:
        user_courses = calendar["courses"]
        timetable_available = True
    else:
        # Older student records may have a timetable but no semester metadata.
        # Keep those weekly lessons in the conflict check as well.
        user_courses = [dict(row) for row in db.execute(
            """SELECT s.id, s.weekday, s.kind, s.title, s.start, s.end, s.date,
                      c.building, c.name AS classroom
               FROM schedule AS s
               JOIN classrooms AS c ON c.id = s.classroom_id
               WHERE s.student_id = ?
               ORDER BY s.weekday, s.start, s.id""",
            (args.student_id,),
        )]
        timetable_available = bool(user_courses)
    if not timetable_available:
        return {
            "date": day,
            "start": args.start,
            "end": args.end,
            "timetable_available": False,
            "conflicts": [],
            "items": [],
        }
    adjustments = calendar["adjustments"] if calendar else []
    semester = calendar["semester"] if calendar else None
    conflicts = []
    if semester:
        events = expand_course_events(
            user_courses, semester["start"], semester["end"], adjustments
        )
        conflicts = [
            {
                "title": event.course,
                "date": event.date.isoformat(),
                "start": event.start,
                "end": event.end,
                "location": event.room,
            }
            for event in events if _event_overlaps(event, args.date, args.start, args.end)
        ]
    else:
        for course in user_courses:
            if course.get("kind") != "course":
                continue
            occurs = course.get("date") == day or (
                not course.get("date") and course.get("weekday") == args.date.isoweekday()
            )
            if occurs and course["start"] < args.end and args.start < course["end"]:
                conflicts.append({
                    "title": course["title"], "date": day,
                    "start": course["start"], "end": course["end"],
                    "location": f"{course.get('building', '')} {course.get('classroom', '')}".strip(),
                })

    room_schedules = [dict(row) for row in db.execute(
        """SELECT room_id, date, start, end FROM room_blocks WHERE date = ?
           UNION ALL
           SELECT classroom_id AS room_id, date, start, end FROM schedule WHERE date = ?""",
        (day, day),
    )]

    # Expand recurring classes with the same teaching-week and adjustment rules
    # used by the student's own timetable, then associate events with their rooms.
    student_ids = [row[0] for row in db.execute("SELECT DISTINCT student_id FROM schedule")]
    for student_id in student_ids:
        other_calendar = get_course_calendar(db, student_id)
        if not other_calendar:
            # Keep basic weekly occupancy useful for older databases without terms.
            rows = db.execute(
                """SELECT classroom_id AS room_id, weekday, start, end FROM schedule
                   WHERE student_id = ? AND kind = 'course' AND date IS NULL""",
                (student_id,),
            )
            room_schedules.extend(dict(row) for row in rows)
            continue
        term = other_calendar["semester"]
        events = expand_course_events(
            other_calendar["courses"], term["start"], term["end"], other_calendar["adjustments"]
        )
        for event in events:
            if event.date != args.date:
                continue
            room_id = room_by_location.get(_location_key(event.room))
            if room_id:
                room_schedules.append({
                    "room_id": room_id, "date": day,
                    "start": event.start, "end": event.end,
                })

    items = find_available_rooms(
        candidates,
        user_courses,
        args.date,
        args.start,
        args.end,
        campus=args.campus,
        room_type=args.room_type,
        room_schedules=room_schedules,
        semester_start=semester["start"] if semester else None,
        semester_end=semester["end"] if semester else None,
        adjustments=adjustments,
    )
    return {
        "date": day,
        "start": args.start,
        "end": args.end,
        "timetable_available": timetable_available,
        "conflicts": conflicts,
        "items": items,
    }
