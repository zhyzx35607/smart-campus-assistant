"""课程作业截止时间的 SQLite 读写。"""

from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from smart_campus_assistant.coursework_deadlines import (
    classify_deadline,
    normalize_due_at,
    resolve_timezone,
)

Actor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                                         pattern=r"^[A-Za-z0-9_-]+$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Course = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CourseworkWrite(Request):
    student_id: Actor
    title: Title
    course: Course
    due_at: datetime
    notes: Annotated[str, StringConstraints(max_length=2000)] = ""
    submit_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None

    @field_validator("due_at")
    @classmethod
    def timezone_required(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("截止时间必须包含时区偏移。")
        return value

    @field_validator("submit_url")
    @classmethod
    def http_link_only(cls, value):
        if value is None or value == "":
            return None
        try:
            parts = urlsplit(value)
            hostname = parts.hostname
            port = parts.port
        except ValueError as error:
            raise ValueError("提交链接必须使用有效的 http 或 https 地址。") from error
        if parts.scheme not in {"http", "https"} or not hostname or port == 0:
            raise ValueError("提交链接必须使用 http 或 https 地址。")
        return value


class CourseworkCompletion(Request):
    student_id: Actor
    completed: bool


def list_coursework(db, student_id, course=None, time_zone_name="Asia/Shanghai"):
    time_zone = _timezone(time_zone_name)
    query = "SELECT * FROM coursework_deadlines WHERE student_id = ?"
    parameters = [student_id]
    if course:
        query += " AND course = ?"
        parameters.append(course)
    query += " ORDER BY due_at, id"
    rows = db.execute(query, parameters).fetchall()
    now = datetime.now(UTC)
    return {"items": [_item(row, now, time_zone) for row in rows]}


def create_coursework(db, args):
    _validate_course(db, args.student_id, args.course)
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    cursor = db.execute(
        "INSERT INTO coursework_deadlines "
        "(student_id, title, course, due_at, notes, submit_url, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (args.student_id, args.title, args.course, normalize_due_at(args.due_at),
         args.notes, args.submit_url, now, now),
    )
    return {"item": get_coursework(db, cursor.lastrowid, args.student_id)}


def update_coursework(db, item_id, args):
    _owned_coursework(db, item_id, args.student_id)
    _validate_course(db, args.student_id, args.course)
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    db.execute(
        "UPDATE coursework_deadlines SET title = ?, course = ?, due_at = ?, notes = ?, "
        "submit_url = ?, updated_at = ? WHERE id = ? AND student_id = ?",
        (args.title, args.course, normalize_due_at(args.due_at), args.notes, args.submit_url,
         now, item_id, args.student_id),
    )
    return {"item": get_coursework(db, item_id, args.student_id)}


def set_coursework_completion(db, item_id, args):
    _owned_coursework(db, item_id, args.student_id)
    completed_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    db.execute(
        "UPDATE coursework_deadlines SET completed = ?, completed_at = "
        "CASE WHEN ? = 0 THEN NULL ELSE COALESCE(completed_at, ?) END, updated_at = ? "
        "WHERE id = ? AND student_id = ?",
        (int(args.completed), int(args.completed), completed_at, completed_at, item_id, args.student_id),
    )
    return {"item": get_coursework(db, item_id, args.student_id)}


def delete_coursework(db, item_id, student_id):
    _owned_coursework(db, item_id, student_id)
    db.execute("DELETE FROM coursework_deadlines WHERE id = ? AND student_id = ?", (item_id, student_id))
    return {"deleted": True}


def get_coursework(db, item_id, student_id, time_zone_name="Asia/Shanghai"):
    row = _owned_coursework(db, item_id, student_id)
    return _item(row, datetime.now(UTC), _timezone(time_zone_name))


def _owned_coursework(db, item_id, student_id):
    row = db.execute(
        "SELECT * FROM coursework_deadlines WHERE id = ? AND student_id = ?", (item_id, student_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "没有找到这项课程作业。")
    return row


def _validate_course(db, student_id, course):
    row = db.execute(
        "SELECT 1 FROM schedule WHERE student_id = ? AND kind = 'course' AND title = ? LIMIT 1",
        (student_id, course),
    ).fetchone()
    if row is None:
        raise HTTPException(422, "请选择该学生课表中的课程。")


def _item(row, now, time_zone):
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "title": row["title"],
        "course": row["course"],
        "due_at": row["due_at"],
        "notes": row["notes"],
        "submit_url": row["submit_url"],
        "completed": bool(row["completed"]),
        "completed_at": row["completed_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "due_group": classify_deadline(row["due_at"], now=now, time_zone=time_zone,
                                        completed=bool(row["completed"])),
    }


def _timezone(name):
    try:
        return resolve_timezone(name)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
