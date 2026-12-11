"""持久化学生的近期作业与今日清单。"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from .coursework_deadlines import (
    CourseworkCompletion,
    _item,
    _timezone,
    set_coursework_completion,
)

Actor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                                         pattern=r"^[A-Za-z0-9_-]+$")]


class FocusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: Actor


def list_assignment_focus(db, student_id, time_zone_name="Asia/Shanghai"):
    time_zone = _timezone(time_zone_name)
    now = datetime.now(UTC)
    selected_rows = db.execute(
        "SELECT c.*, f.created_at AS focus_added_at FROM assignment_focus f "
        "JOIN coursework_deadlines c ON c.id = f.coursework_id "
        "WHERE f.student_id = ? AND c.student_id = ? ORDER BY c.due_at, c.id",
        (student_id, student_id),
    ).fetchall()
    selected_ids = {row["id"] for row in selected_rows}
    recent_rows = db.execute(
        "SELECT * FROM coursework_deadlines WHERE student_id = ? AND completed = 0 "
        "AND due_at <= ? ORDER BY due_at, id",
        (student_id, (now + timedelta(days=14)).isoformat(timespec="seconds").replace("+00:00", "Z")),
    ).fetchall()
    return {
        "recent_items": [
            _item(row, now, time_zone) for row in recent_rows if row["id"] not in selected_ids
        ],
        "today_items": [
            {**_item(row, now, time_zone), "focus_added_at": row["focus_added_at"]}
            for row in selected_rows
        ],
    }


def add_assignment(db, coursework_id, args):
    _owned_coursework(db, coursework_id, args.student_id)
    added_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    db.execute(
        "INSERT OR IGNORE INTO assignment_focus (student_id, coursework_id, created_at) "
        "VALUES (?, ?, ?)",
        (args.student_id, coursework_id, added_at),
    )
    return {"item": _focused_coursework(db, coursework_id, args.student_id)}


def remove_assignment(db, coursework_id, student_id):
    _owned_coursework(db, coursework_id, student_id)
    db.execute(
        "DELETE FROM assignment_focus WHERE student_id = ? AND coursework_id = ?",
        (student_id, coursework_id),
    )
    return {"deleted": True}


def set_assignment_completion(db, coursework_id, args):
    _owned_coursework(db, coursework_id, args.student_id)
    selected = db.execute(
        "SELECT 1 FROM assignment_focus WHERE student_id = ? AND coursework_id = ?",
        (args.student_id, coursework_id),
    ).fetchone()
    if selected is None:
        raise HTTPException(404, "这项作业尚未加入今日清单。")
    result = set_coursework_completion(
        db, coursework_id,
        CourseworkCompletion(student_id=args.student_id, completed=args.completed),
    )
    return {"item": {**result["item"], "focus_added_at": _focus_added_at(db, coursework_id, args.student_id)}}


def _focused_coursework(db, coursework_id, student_id):
    row = db.execute(
        "SELECT c.*, f.created_at AS focus_added_at FROM assignment_focus f "
        "JOIN coursework_deadlines c ON c.id = f.coursework_id "
        "WHERE f.student_id = ? AND c.student_id = ? AND c.id = ?",
        (student_id, student_id, coursework_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "没有找到这项今日作业。")
    return {**_item(row, datetime.now(UTC), _timezone("Asia/Shanghai")),
            "focus_added_at": row["focus_added_at"]}


def _focus_added_at(db, coursework_id, student_id):
    row = db.execute(
        "SELECT created_at FROM assignment_focus WHERE student_id = ? AND coursework_id = ?",
        (student_id, coursework_id),
    ).fetchone()
    return row["created_at"]


def _owned_coursework(db, coursework_id, student_id):
    row = db.execute(
        "SELECT 1 FROM coursework_deadlines WHERE id = ? AND student_id = ?",
        (coursework_id, student_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "没有找到这项课程作业。")
    return row
