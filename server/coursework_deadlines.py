"""课程作业截止时间的 SQLite 读写。"""

import json
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from smart_campus_assistant.assignment_board import (
    assignment_progress,
    filter_assignments,
    normalize_steps,
)
from smart_campus_assistant.coursework_deadlines import (
    classify_deadline,
    normalize_due_at,
    resolve_timezone,
)

Actor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                                         pattern=r"^[A-Za-z0-9_-]+$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Course = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
StepId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
StepText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Priority = Literal["low", "medium", "high"]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CourseworkStep(Request):
    id: StepId | None = None
    text: StepText
    completed: bool = False


class CourseworkWrite(Request):
    student_id: Actor
    title: Title
    course: Course
    due_at: datetime
    notes: Annotated[str, StringConstraints(max_length=2000)] = ""
    submit_url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    priority: Priority | None = None
    steps: Annotated[list[CourseworkStep], Field(max_length=50)] | None = None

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

    @field_validator("steps")
    @classmethod
    def unique_step_ids(cls, value):
        if value is None:
            return value
        ids = [step.id for step in value if step.id]
        if len(ids) != len(set(ids)):
            raise ValueError("作业步骤 ID 不能重复。")
        return value


class CourseworkCompletion(Request):
    student_id: Actor
    completed: bool


def list_coursework(
    db, student_id, course=None, time_zone_name="Asia/Shanghai", due_from=None, due_to=None
):
    time_zone = _timezone(time_zone_name)
    query = "SELECT * FROM coursework_deadlines WHERE student_id = ?"
    parameters = [student_id]
    if course:
        query += " AND course = ?"
        parameters.append(course)
    query += " ORDER BY due_at, id"
    rows = db.execute(query, parameters).fetchall()
    now = datetime.now(UTC)
    items = [_item(row, now, time_zone) for row in rows]
    try:
        items = filter_assignments(
            items, due_from=due_from, due_to=due_to, time_zone=time_zone
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {"items": items}


def export_coursework_calendar(
    db, student_id, course=None, include_completed=False, reminder_minutes=60, item_ids=None
):
    """Serialize a student's saved coursework deadlines as an importable ICS calendar."""
    selected_ids = _normalize_export_item_ids(item_ids)
    query = "SELECT * FROM coursework_deadlines WHERE student_id = ?"
    parameters = [student_id]
    if selected_ids is not None:
        query += f" AND id IN ({', '.join('?' for _ in selected_ids)}) AND completed = 0"
        parameters.extend(selected_ids)
    elif not include_completed:
        query += " AND completed = 0"
    if course:
        query += " AND course = ?"
        parameters.append(course)
    query += " ORDER BY due_at, id"
    rows = db.execute(query, parameters).fetchall()
    stamped = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Nebula University//Coursework Deadlines//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:课程作业截止提醒",
    ]
    for row in rows:
        due_at_value = row["due_at"]
        if due_at_value.endswith("Z"):
            due_at_value = due_at_value[:-1] + "+00:00"
        due_at = datetime.fromisoformat(due_at_value)
        due_utc = due_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        title = row["title"]
        description = [f"课程：{row['course']}"]
        if row["notes"].strip():
            description.append(row["notes"].strip())
        if row["submit_url"]:
            description.append(f"提交链接：{row['submit_url']}")
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:coursework-{row['id']}@nebula-campus",
            f"DTSTAMP:{stamped}",
            f"DTSTART:{due_utc}",
            f"SUMMARY:{_escape_ics('作业截止：' + title)}",
            f"DESCRIPTION:{_escape_ics(chr(10).join(description))}",
            "BEGIN:VALARM",
            f"TRIGGER:-PT{reminder_minutes}M",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape_ics('课程作业即将截止：' + title)}",
            "END:VALARM",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ics(line) for line in lines) + "\r\n"


def _normalize_export_item_ids(item_ids):
    if item_ids is None or item_ids == []:
        return None
    if not isinstance(item_ids, (list, tuple)):
        item_ids = [item_ids]
    normalized = []
    for item_id in item_ids:
        if isinstance(item_id, bool):
            raise HTTPException(422, "作业 ID 必须是正整数。")
        value = str(item_id)
        if not value.isascii() or not value.isdecimal():
            raise HTTPException(422, "作业 ID 必须是正整数。")
        parsed = int(value)
        if parsed < 1 or parsed > 9223372036854775807:
            raise HTTPException(422, "作业 ID 必须是正整数。")
        normalized.append(parsed)
    return list(dict.fromkeys(normalized))


def _escape_ics(value):
    value = "".join(char for char in value if char in "\n\t" or ord(char) >= 32)
    return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n") \
        .replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _fold_ics(line):
    """Fold content lines at the RFC 5545 75-octet limit, counting UTF-8 bytes."""
    parts = []
    current = ""
    byte_count = 0
    for char in line:
        size = len(char.encode("utf-8"))
        if byte_count + size > 75:
            parts.append(current)
            current = " "
            byte_count = 1
        current += char
        byte_count += size
    parts.append(current)
    return "\r\n".join(parts)


def create_coursework(db, args):
    _validate_course(db, args.student_id, args.course)
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    cursor = db.execute(
        "INSERT INTO coursework_deadlines "
        "(student_id, title, course, due_at, notes, submit_url, priority, steps, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (args.student_id, args.title, args.course, normalize_due_at(args.due_at),
         args.notes, args.submit_url, args.priority or "medium",
         json.dumps(normalize_steps(args.steps), ensure_ascii=False), now, now),
    )
    return {"item": get_coursework(db, cursor.lastrowid, args.student_id)}


def update_coursework(db, item_id, args):
    current = _owned_coursework(db, item_id, args.student_id)
    _validate_course(db, args.student_id, args.course)
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    priority = args.priority or current["priority"]
    steps = json.dumps(
        normalize_steps(args.steps) if args.steps is not None else json.loads(current["steps"]),
        ensure_ascii=False,
    )
    db.execute(
        "UPDATE coursework_deadlines SET title = ?, course = ?, due_at = ?, notes = ?, "
        "submit_url = ?, priority = ?, steps = ?, updated_at = ? WHERE id = ? AND student_id = ?",
        (args.title, args.course, normalize_due_at(args.due_at), args.notes, args.submit_url,
         priority, steps, now, item_id, args.student_id),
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
    steps = json.loads(row["steps"] or "[]")
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "title": row["title"],
        "course": row["course"],
        "due_at": row["due_at"],
        "notes": row["notes"],
        "submit_url": row["submit_url"],
        "completed": bool(row["completed"]),
        "priority": row["priority"],
        "steps": steps,
        "progress": assignment_progress(steps),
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
