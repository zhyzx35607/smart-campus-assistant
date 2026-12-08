"""个人考试行程的 SQLite API 逻辑。"""

from datetime import date as Date
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StringConstraints, field_validator, model_validator

from .models import Actor, Request, Time

ExamText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ExamOptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class ExamItineraryWrite(Request):
    student_id: Actor
    course: ExamOptionalText | None = None
    title: ExamOptionalText | None = None
    date: Date
    start: Time
    duration_minutes: Annotated[int, Field(ge=1, le=1440)]
    location: ExamText
    notes: Annotated[str, StringConstraints(max_length=2000)] = ""
    packing_items: Annotated[str, StringConstraints(max_length=2000)] = ""

    @field_validator("course", "title", mode="before")
    @classmethod
    def empty_exam_name(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def has_course_or_title(self):
        if not self.course and not self.title:
            raise ValueError("请选择个人课程或填写考试名称。")
        return self


def list_exams(db, student_id):
    rows = db.execute(
        "SELECT * FROM exam_itinerary_items WHERE student_id = ? ORDER BY date, start, id",
        (student_id,),
    ).fetchall()
    items = [_item(row) for row in rows]

    # The domain helper compares real intervals as half-open ranges, including exams
    # whose duration continues past midnight.
    from smart_campus_assistant.exam_itinerary import overlap_pairs

    by_id = {item["id"]: item for item in items}
    for item in items:
        item["conflicts_with"] = []
    for left, right in overlap_pairs(items):
        by_id[left["id"]]["conflicts_with"].append(_conflict_summary(right))
        by_id[right["id"]]["conflicts_with"].append(_conflict_summary(left))
    return {"items": items}


def create_exam(db, args):
    now = _now()
    cursor = db.execute(
        "INSERT INTO exam_itinerary_items "
        "(student_id, course, title, date, start, duration_minutes, location, notes, packing_items, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (*_values(args), now, now),
    )
    return {"item": _owned_item(db, cursor.lastrowid, args.student_id)}


def update_exam(db, item_id, args):
    _owned_row(db, item_id, args.student_id)
    values = _values(args)
    db.execute(
        "UPDATE exam_itinerary_items SET course = ?, title = ?, date = ?, start = ?, "
        "duration_minutes = ?, location = ?, notes = ?, packing_items = ?, updated_at = ? "
        "WHERE id = ? AND student_id = ?",
        (*values[1:], _now(), item_id, args.student_id),
    )
    return {"item": _owned_item(db, item_id, args.student_id)}


def delete_exam(db, item_id, student_id):
    _owned_row(db, item_id, student_id)
    db.execute("DELETE FROM exam_itinerary_items WHERE id = ? AND student_id = ?", (item_id, student_id))
    return {"deleted": True}


def _values(args):
    return (
        args.student_id,
        args.course,
        args.title,
        args.date.isoformat(),
        args.start,
        args.duration_minutes,
        args.location,
        args.notes,
        args.packing_items,
    )


def _owned_item(db, item_id, student_id):
    # Rebuild the list so the saved response includes fresh conflict information.
    result = list_exams(db, student_id)
    item = next((entry for entry in result["items"] if entry["id"] == item_id), None)
    if item is None:
        raise HTTPException(404, "没有找到这场个人考试。")
    return item


def _owned_row(db, item_id, student_id):
    row = db.execute(
        "SELECT id FROM exam_itinerary_items WHERE id = ? AND student_id = ?",
        (item_id, student_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "没有找到这场个人考试。")
    return row


def _item(row):
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "course": row["course"],
        "title": row["title"],
        "date": row["date"],
        "start": row["start"],
        "duration_minutes": row["duration_minutes"],
        "location": row["location"],
        "notes": row["notes"],
        "packing_items": row["packing_items"],
    }


def _conflict_summary(item):
    return {key: item[key] for key in (
        "id", "course", "title", "date", "start", "duration_minutes", "location",
    )}


def _now():
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
