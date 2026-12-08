"""Office-hour slot publishing, student booking, and appointment views."""

from datetime import datetime

from .models import OfficeHourSlotCreate
from .services import ToolError


def list_slots(db, instructor_id=None, course_code=None):
    now = datetime.now()
    filters = ["s.date > ? OR (s.date = ? AND s.start > ?)"]
    values = [now.date().isoformat(), now.date().isoformat(), now.strftime("%H:%M:%S")]
    if instructor_id:
        filters.append("s.instructor_id = ?")
        values.append(instructor_id)
    else:
        filters.append("s.status = 'available'")
    if course_code:
        filters.append("(lower(s.course_code) = lower(?) OR instr(lower(s.course_title), lower(?)) > 0)")
        values.append(course_code)
        values.append(course_code)
    rows = db.execute(
        f"""SELECT s.*, a.student_id FROM office_hour_slots s
            LEFT JOIN office_hour_appointments a
              ON a.slot_id = s.id AND a.status = 'booked'
            WHERE {' AND '.join(f'({value})' if value.startswith('s.date >') else value for value in filters)}
            ORDER BY s.date, s.start, s.id""",
        values,
    )
    return {"items": [_slot(row) for row in rows]}


def publish_slot(db, args: OfficeHourSlotCreate):
    overlap = db.execute(
        """SELECT 1 FROM office_hour_slots
           WHERE instructor_id = ? AND date = ? AND start < ? AND end > ? LIMIT 1""",
        (args.instructor_id, args.date.isoformat(), args.end, args.start),
    ).fetchone()
    if overlap:
        raise ToolError(409, "This instructor already has an office-hour slot at that time.")
    row = db.execute(
        """INSERT INTO office_hour_slots
           (instructor_id, instructor_name, course_code, course_title, date, start, end, location, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *""",
        (
            args.instructor_id, args.instructor_name, args.course_code, args.course_title,
            args.date.isoformat(), args.start, args.end, args.location, args.notes,
        ),
    ).fetchone()
    return {"item": _slot(row)}


def book_slot(db, slot_id, student_id):
    slot = _get_slot(db, slot_id)
    if slot["status"] != "available":
        raise ToolError(409, "This office-hour slot is already booked.")
    if not _is_upcoming(slot):
        raise ToolError(409, "This office-hour slot has already passed.")
    overlap = db.execute(
        """SELECT 1 FROM office_hour_appointments a
           JOIN office_hour_slots s ON s.id = a.slot_id
           WHERE a.student_id = ? AND a.status = 'booked' AND s.date = ?
             AND s.start < ? AND s.end > ? LIMIT 1""",
        (student_id, slot["date"], slot["end"], slot["start"]),
    ).fetchone()
    if overlap:
        raise ToolError(409, "You already have an appointment during this time.")
    appointment = db.execute(
        """INSERT INTO office_hour_appointments (slot_id, student_id)
           VALUES (?, ?) RETURNING id""",
        (slot_id, student_id),
    ).fetchone()
    db.execute("UPDATE office_hour_slots SET status = 'booked' WHERE id = ?", (slot_id,))
    return {"item": _appointment(db, appointment["id"])}


def cancel_appointment(db, appointment_id, student_id):
    appointment = db.execute(
        """SELECT a.*, s.* FROM office_hour_appointments a
           JOIN office_hour_slots s ON s.id = a.slot_id WHERE a.id = ?""",
        (appointment_id,),
    ).fetchone()
    if appointment is None or appointment["student_id"] != student_id:
        raise ToolError(404, "No matching office-hour appointment was found.")
    if appointment["status"] != "booked":
        raise ToolError(409, "This appointment has already been cancelled.")
    db.execute(
        """UPDATE office_hour_appointments SET status = 'cancelled',
           cancelled_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?""",
        (appointment_id,),
    )
    db.execute("UPDATE office_hour_slots SET status = 'available' WHERE id = ?", (appointment["slot_id"],))
    return {"item": _appointment(db, appointment_id)}


def list_appointments(db, *, student_id=None, instructor_id=None):
    if student_id:
        where, actor = "a.student_id = ?", student_id
    else:
        where, actor = "s.instructor_id = ?", instructor_id
    now = datetime.now()
    rows = db.execute(
        f"""SELECT a.id AS appointment_id, a.student_id, a.status AS appointment_status, s.*
            FROM office_hour_appointments a JOIN office_hour_slots s ON s.id = a.slot_id
            WHERE a.status = 'booked' AND {where}
              AND (s.date > ? OR (s.date = ? AND s.start > ?))
            ORDER BY s.date, s.start, a.id""",
        (actor, now.date().isoformat(), now.date().isoformat(), now.strftime("%H:%M:%S")),
    )
    return {"items": [_appointment_row(row) for row in rows]}


def _get_slot(db, slot_id):
    slot = db.execute("SELECT * FROM office_hour_slots WHERE id = ?", (slot_id,)).fetchone()
    if slot is None:
        raise ToolError(404, "No office-hour slot was found.")
    return slot


def _is_upcoming(slot):
    now = datetime.now()
    start = datetime.strptime(f"{slot['date']} {slot['start']}", "%Y-%m-%d %H:%M")
    return start > now


def _appointment(db, appointment_id):
    row = db.execute(
        """SELECT a.id AS appointment_id, a.student_id, a.status AS appointment_status, s.*
           FROM office_hour_appointments a JOIN office_hour_slots s ON s.id = a.slot_id
           WHERE a.id = ?""",
        (appointment_id,),
    ).fetchone()
    return _appointment_row(row)


def _appointment_row(row):
    item = _slot(row)
    item.update(appointment_id=row["appointment_id"], student_id=row["student_id"])
    item["appointment_status"] = row["appointment_status"]
    return item


def _slot(row):
    return {
        "id": row["id"],
        "instructor_id": row["instructor_id"],
        "instructor_name": row["instructor_name"],
        "course_code": row["course_code"],
        "course_title": row["course_title"],
        "date": row["date"],
        "start": row["start"],
        "end": row["end"],
        "location": row["location"],
        "notes": row["notes"],
        "status": row["status"],
        "student_id": dict(row).get("student_id"),
    }
