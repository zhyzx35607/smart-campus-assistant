"""Create and track daily review tasks from a student's campus records."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Actor = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                      pattern=r"^[A-Za-z0-9_-]+$"),
]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
SourceType = Literal["course", "coursework", "exam", "scheduled_exam"]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskCreate(Request):
    title: TaskTitle
    scheduled_date: date = Field(alias="date")
    estimated_minutes: Annotated[int, Field(ge=1, le=1440)]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class PlanCreate(Request):
    student_id: Actor
    source_type: SourceType
    source_id: Annotated[int, Field(gt=0)]
    tasks: Annotated[list[TaskCreate], Field(min_length=1, max_length=30)]


class TaskCompletion(Request):
    student_id: Actor
    completed: bool


class TaskDate(Request):
    student_id: Actor
    scheduled_date: date


def list_sources(db, student_id):
    """Return distinct courses and the student's open assignments and exams."""
    items = []
    courses = db.execute(
        "SELECT MIN(id) AS id, title FROM schedule "
        "WHERE student_id = ? AND kind = 'course' GROUP BY title ORDER BY title",
        (student_id,),
    ).fetchall()
    items.extend(
        {
            "source_type": "course",
            "source_id": row["id"],
            "title": row["title"],
            "course": row["title"],
            "due_date": None,
        }
        for row in courses
    )

    coursework = db.execute(
        "SELECT id, title, course, due_at FROM coursework_deadlines "
        "WHERE student_id = ? AND completed = 0 ORDER BY due_at, id",
        (student_id,),
    ).fetchall()
    items.extend(
        {
            "source_type": "coursework",
            "source_id": row["id"],
            "title": row["title"],
            "course": row["course"],
            "due_date": _date_part(row["due_at"]),
        }
        for row in coursework
    )

    exams = db.execute(
        "SELECT id, course, title, date AS due_date FROM exam_itinerary_items "
        "WHERE student_id = ? ORDER BY date, start, id",
        (student_id,),
    ).fetchall()
    items.extend(
        {
            "source_type": "exam",
            "source_id": row["id"],
            "title": row["title"] or row["course"],
            "course": row["course"] or row["title"],
            "due_date": row["due_date"],
        }
        for row in exams
    )

    scheduled_exams = db.execute(
        "SELECT id, title, date AS due_date FROM schedule "
        "WHERE student_id = ? AND kind = 'exam' AND date IS NOT NULL ORDER BY date, id",
        (student_id,),
    ).fetchall()
    items.extend(
        {
            "source_type": "scheduled_exam",
            "source_id": row["id"],
            "title": row["title"],
            "course": row["title"],
            "due_date": row["due_date"],
        }
        for row in scheduled_exams
    )
    return {"items": items}


def list_tasks(db, student_id, on_date=None):
    query = (
        "SELECT t.id, t.plan_id, t.title, t.scheduled_date, t.estimated_minutes, "
        "t.completed, t.completed_at, p.source_title, p.source_type, p.source_id, "
        "p.course, p.due_date FROM study_review_tasks AS t "
        "JOIN study_review_plans AS p ON p.id = t.plan_id WHERE p.student_id = ?"
    )
    parameters = [student_id]
    if on_date:
        query += " AND t.scheduled_date = ?"
        parameters.append(on_date.isoformat())
    query += " ORDER BY t.scheduled_date, t.completed, p.due_date, t.id"
    rows = db.execute(query, parameters).fetchall()
    return {"items": [_task(row) for row in rows]}


def create_plan(db, args):
    source = _source(db, args.student_id, args.source_type, args.source_id)
    due_date = source["due_date"]
    if due_date:
        late_tasks = [task for task in args.tasks if task.scheduled_date.isoformat() >= due_date]
        if late_tasks:
            raise HTTPException(422, f"复习任务日期必须早于来源日期 {due_date}。")

    created_at = _now()
    cursor = db.execute(
        "INSERT INTO study_review_plans "
        "(student_id, source_type, source_id, source_title, course, due_date, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (args.student_id, args.source_type, args.source_id, source["source_title"],
         source["course"], due_date, created_at),
    )
    plan_id = cursor.lastrowid
    db.executemany(
        "INSERT INTO study_review_tasks (plan_id, title, scheduled_date, estimated_minutes) "
        "VALUES (?, ?, ?, ?)",
        [(plan_id, task.title, task.scheduled_date.isoformat(), task.estimated_minutes)
         for task in args.tasks],
    )
    tasks = db.execute(
        "SELECT t.id, t.plan_id, t.title, t.scheduled_date, t.estimated_minutes, "
        "t.completed, t.completed_at, p.source_title, p.source_type, p.source_id, "
        "p.course, p.due_date FROM study_review_tasks AS t "
        "JOIN study_review_plans AS p ON p.id = t.plan_id WHERE t.plan_id = ? "
        "ORDER BY t.scheduled_date, t.id",
        (plan_id,),
    ).fetchall()
    return {"item": {"plan_id": plan_id, "tasks": [_task(row) for row in tasks]}}


def set_task_completion(db, task_id, args):
    _owned_task(db, task_id, args.student_id)
    completed_at = _now() if args.completed else None
    db.execute(
        "UPDATE study_review_tasks SET completed = ?, completed_at = ? WHERE id = ?",
        (int(args.completed), completed_at, task_id),
    )
    return {"item": _task_row(db, task_id)}


def set_task_date(db, task_id, args):
    task = _owned_task(db, task_id, args.student_id)
    if task["completed"]:
        raise HTTPException(409, "已完成的复习任务不能更改日期。")
    scheduled_date = args.scheduled_date.isoformat()
    due_date = task["due_date"]
    if due_date and scheduled_date >= due_date:
        raise HTTPException(422, f"复习任务日期必须早于来源日期 {due_date}。")
    db.execute(
        "UPDATE study_review_tasks SET scheduled_date = ? WHERE id = ?",
        (scheduled_date, task_id),
    )
    return {"item": _task_row(db, task_id)}


def _source(db, student_id, source_type, source_id):
    if source_type == "course":
        row = db.execute(
            "SELECT title FROM schedule WHERE id = ? AND student_id = ? AND kind = 'course'",
            (source_id, student_id),
        ).fetchone()
        if row:
            return {"source_title": row["title"], "course": row["title"], "due_date": None}
    elif source_type == "coursework":
        row = db.execute(
            "SELECT title, course, due_at FROM coursework_deadlines "
            "WHERE id = ? AND student_id = ? AND completed = 0",
            (source_id, student_id),
        ).fetchone()
        if row:
            return {
                "source_title": row["title"],
                "course": row["course"],
                "due_date": _date_part(row["due_at"]),
            }
    elif source_type == "exam":
        row = db.execute(
            "SELECT course, title, date FROM exam_itinerary_items "
            "WHERE id = ? AND student_id = ?",
            (source_id, student_id),
        ).fetchone()
        if row:
            return {
                "source_title": row["title"] or row["course"],
                "course": row["course"] or row["title"],
                "due_date": row["date"],
            }
    elif source_type == "scheduled_exam":
        row = db.execute(
            "SELECT title, date FROM schedule "
            "WHERE id = ? AND student_id = ? AND kind = 'exam' AND date IS NOT NULL",
            (source_id, student_id),
        ).fetchone()
        if row:
            return {"source_title": row["title"], "course": row["title"], "due_date": row["date"]}
    raise HTTPException(404, "没有找到这项课程、作业或考试。")


def _owned_task(db, task_id, student_id):
    row = db.execute(
        "SELECT t.id, t.plan_id, t.completed, p.source_type, p.source_id, "
        "p.source_title, p.course, p.due_date FROM study_review_tasks AS t "
        "JOIN study_review_plans AS p ON p.id = t.plan_id "
        "WHERE t.id = ? AND p.student_id = ?",
        (task_id, student_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "没有找到这项复习任务。")
    return row


def _task_row(db, task_id):
    row = db.execute(
        "SELECT t.id, t.plan_id, t.title, t.scheduled_date, t.estimated_minutes, "
        "t.completed, t.completed_at, p.source_title, p.source_type, p.source_id, "
        "p.course, p.due_date FROM study_review_tasks AS t "
        "JOIN study_review_plans AS p ON p.id = t.plan_id WHERE t.id = ?",
        (task_id,),
    ).fetchone()
    return _task(row)


def _task(row):
    return {
        "id": row["id"],
        "plan_id": row["plan_id"],
        "title": row["title"],
        "date": row["scheduled_date"],
        "estimated_minutes": row["estimated_minutes"],
        "completed": bool(row["completed"]),
        "completed_at": row["completed_at"],
        "source_title": row["source_title"],
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "course": row["course"],
        "due_date": row["due_date"],
    }


def _date_part(value):
    return value[:10] if value else None


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
