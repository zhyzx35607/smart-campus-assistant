"""SQLite persistence for student exam study plans."""

import json
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException

from smart_campus_assistant.exam_study_planner.planner import (
    allocate_tasks,
    available_minutes,
)


def create_plan(db, args):
    weekly = args.weekly_availability
    cursor = db.execute(
        "INSERT INTO exam_study_plans (student_id, course, exam_date, weekly_availability) "
        "VALUES (?, ?, ?, ?)",
        (args.student_id, args.course, args.exam_date.isoformat(), json.dumps(weekly)),
    )
    plan_id = cursor.lastrowid
    chapters = [
        {"chapter": chapter.name, "estimated_minutes": chapter.estimated_minutes, "sequence": index}
        for index, chapter in enumerate(args.chapters)
    ]
    segments = allocate_tasks(chapters, weekly, date.today(), args.exam_date)
    _insert_segments(db, plan_id, segments)
    return {"item": _plan(db, plan_id)}


def list_plans(db, student_id):
    rows = db.execute(
        "SELECT id FROM exam_study_plans WHERE student_id = ? ORDER BY exam_date, id",
        (student_id,),
    ).fetchall()
    return {"items": [_plan(db, row["id"]) for row in rows]}


def export_plan_ics(db, plan_id, student_id):
    """Serialize one owned exam plan and its scheduled review tasks as ICS."""
    plan = _owned_plan(db, plan_id, student_id)
    tasks = db.execute(
        "SELECT id, chapter, part, parts, estimated_minutes, scheduled_date, completed "
        "FROM exam_study_tasks WHERE plan_id = ? AND scheduled_date IS NOT NULL "
        "ORDER BY scheduled_date, sequence, part, id",
        (plan_id,),
    ).fetchall()
    stamped = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    exam_date = date.fromisoformat(plan["exam_date"])
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Nebula University//Exam Study Plan//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics_text(plan['course'] + ' 考试复习计划')}",
    ]
    lines.extend(_ics_all_day_event(
        uid=f"exam-plan-{plan_id}-exam@nebula-campus",
        stamped=stamped,
        start=exam_date,
        summary=f"{plan['course']} 考试",
    ))
    for task in tasks:
        task_date = date.fromisoformat(task["scheduled_date"])
        title = task["chapter"]
        if task["parts"] > 1:
            title += f"（第 {task['part']}/{task['parts']} 次）"
        description = f"预计用时：{task['estimated_minutes']} 分钟"
        if task["completed"]:
            description += "\n已完成"
        lines.extend(_ics_all_day_event(
            uid=f"exam-plan-{plan_id}-task-{task['id']}@nebula-campus",
            stamped=stamped,
            start=task_date,
            summary=f"复习：{title}",
            description=description,
        ))
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ics_line(line) for line in lines) + "\r\n"


def update_availability(db, plan_id, args):
    plan = _owned_plan(db, plan_id, args.student_id)
    weekly = args.weekly_availability
    completed = db.execute(
        "SELECT scheduled_date, SUM(estimated_minutes) AS minutes FROM exam_study_tasks "
        "WHERE plan_id = ? AND completed = 1 AND scheduled_date >= ? GROUP BY scheduled_date",
        (plan_id, date.today().isoformat()),
    ).fetchall()
    for row in completed:
        if row["minutes"] > available_minutes(weekly, row["scheduled_date"]):
            raise HTTPException(409, "已完成任务超过该日新的可用时间，请保留足够时长。")

    db.execute(
        "UPDATE exam_study_plans SET weekly_availability = ? WHERE id = ?",
        (json.dumps(weekly), plan_id),
    )
    plan = _owned_plan(db, plan_id, args.student_id)
    _reschedule(db, plan)
    return {"item": _plan(db, plan_id)}


def reschedule_plan(db, plan_id, student_id):
    plan = _owned_plan(db, plan_id, student_id)
    _reschedule(db, plan)
    return {"item": _plan(db, plan_id)}


def update_task_completion(db, plan_id, task_id, args):
    _owned_plan(db, plan_id, args.student_id)
    task = db.execute(
        "SELECT scheduled_date FROM exam_study_tasks WHERE id = ? AND plan_id = ?",
        (task_id, plan_id),
    ).fetchone()
    if not task:
        raise HTTPException(404, "没有找到这项复习任务。")
    if args.completed and task["scheduled_date"] is None:
        raise HTTPException(409, "请先为未安排的任务选择日期，或调整可用时间。")
    completed_at = datetime.now(UTC).isoformat(timespec="seconds") if args.completed else None
    db.execute(
        "UPDATE exam_study_tasks SET completed = ?, completed_at = "
        "CASE WHEN ? = 0 THEN NULL ELSE COALESCE(completed_at, ?) END WHERE id = ?",
        (int(args.completed), int(args.completed), completed_at, task_id),
    )
    return {"item": _plan(db, plan_id)}


def update_task_date(db, plan_id, task_id, args):
    plan = _owned_plan(db, plan_id, args.student_id)
    task = db.execute(
        "SELECT scheduled_date, estimated_minutes, completed FROM exam_study_tasks "
        "WHERE id = ? AND plan_id = ?",
        (task_id, plan_id),
    ).fetchone()
    if not task:
        raise HTTPException(404, "没有找到这项复习任务。")
    if task["completed"]:
        raise HTTPException(409, "已完成任务的日期和记录保持不变。")
    if args.scheduled_date >= date.fromisoformat(plan["exam_date"]):
        raise HTTPException(422, "复习任务必须安排在考试日期之前。")

    weekly = json.loads(plan["weekly_availability"])
    scheduled_date = args.scheduled_date.isoformat()
    row = db.execute(
        "SELECT COALESCE(SUM(estimated_minutes), 0) AS minutes FROM exam_study_tasks "
        "WHERE plan_id = ? AND scheduled_date = ? AND id != ?",
        (plan_id, scheduled_date, task_id),
    ).fetchone()
    available = available_minutes(weekly, args.scheduled_date)
    if row["minutes"] + task["estimated_minutes"] > available:
        raise HTTPException(409, f"{scheduled_date} 可用时间不足，请选择其他日期或调整每周时间。")
    db.execute("UPDATE exam_study_tasks SET scheduled_date = ? WHERE id = ?", (scheduled_date, task_id))
    return {"item": _plan(db, plan_id)}


def delete_task(db, plan_id, task_id, student_id):
    _owned_plan(db, plan_id, student_id)
    task = db.execute(
        "SELECT completed FROM exam_study_tasks WHERE id = ? AND plan_id = ?",
        (task_id, plan_id),
    ).fetchone()
    if not task:
        raise HTTPException(404, "没有找到这项复习任务。")
    if task["completed"]:
        raise HTTPException(409, "已完成任务不能移除。")
    db.execute("DELETE FROM exam_study_tasks WHERE id = ?", (task_id,))
    return {"item": _plan(db, plan_id)}


def _reschedule(db, plan):
    plan_id = plan["id"]
    weekly = json.loads(plan["weekly_availability"])
    exam_date = date.fromisoformat(plan["exam_date"])
    today = date.today()
    completed = db.execute(
        "SELECT scheduled_date, SUM(estimated_minutes) AS minutes FROM exam_study_tasks "
        "WHERE plan_id = ? AND completed = 1 AND scheduled_date >= ? GROUP BY scheduled_date",
        (plan_id, today.isoformat()),
    ).fetchall()
    reserved = {row["scheduled_date"]: row["minutes"] for row in completed}
    rows = db.execute(
        "SELECT chapter, sequence, estimated_minutes FROM exam_study_tasks "
        "WHERE plan_id = ? AND completed = 0 ORDER BY sequence, id",
        (plan_id,),
    ).fetchall()
    pending = [dict(row) for row in rows]
    segments = allocate_tasks(pending, weekly, today, exam_date, reserved)
    db.execute("DELETE FROM exam_study_tasks WHERE plan_id = ? AND completed = 0", (plan_id,))
    _insert_segments(db, plan_id, segments)


def _insert_segments(db, plan_id, segments):
    db.executemany(
        "INSERT INTO exam_study_tasks "
        "(plan_id, chapter, sequence, part, parts, estimated_minutes, scheduled_date) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (plan_id, segment["chapter"], segment["sequence"], segment["part"], segment["parts"],
             segment["estimated_minutes"], segment["scheduled_date"])
            for segment in segments
        ],
    )


def _owned_plan(db, plan_id, student_id):
    row = db.execute(
        "SELECT * FROM exam_study_plans WHERE id = ? AND student_id = ?",
        (plan_id, student_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "没有找到这份考试复习计划。")
    return row


def _plan(db, plan_id):
    plan = db.execute("SELECT * FROM exam_study_plans WHERE id = ?", (plan_id,)).fetchone()
    if not plan:
        raise HTTPException(404, "没有找到这份考试复习计划。")
    weekly = json.loads(plan["weekly_availability"])
    rows = db.execute(
        "SELECT id, chapter, sequence, part, parts, estimated_minutes, scheduled_date, completed, completed_at "
        "FROM exam_study_tasks WHERE plan_id = ? ORDER BY sequence, part, id",
        (plan_id,),
    ).fetchall()
    tasks = []
    daily_minutes = {}
    for row in rows:
        chapter = row["chapter"]
        title = f"{chapter}（第 {row['part']}/{row['parts']} 次）" if row["parts"] > 1 else chapter
        task = {
            "id": row["id"], "chapter": chapter, "title": title, "part": row["part"],
            "parts": row["parts"], "estimated_minutes": row["estimated_minutes"],
            "scheduled_date": row["scheduled_date"], "completed": bool(row["completed"]),
            "completed_at": row["completed_at"],
        }
        tasks.append(task)
        if row["scheduled_date"]:
            daily_minutes[row["scheduled_date"]] = daily_minutes.get(row["scheduled_date"], 0) + row["estimated_minutes"]

    daily_dates = set(daily_minutes)
    current = date.today()
    exam_date = date.fromisoformat(plan["exam_date"])
    while current < exam_date:
        if weekly[current.weekday()]:
            daily_dates.add(current.isoformat())
        current += timedelta(days=1)
    days = [
        {
            "date": day,
            "available_minutes": available_minutes(weekly, day),
            "planned_minutes": daily_minutes.get(day, 0),
        }
        for day in sorted(daily_dates)
    ]
    return {
        "id": plan["id"], "student_id": plan["student_id"], "course": plan["course"],
        "exam_date": plan["exam_date"], "weekly_availability": weekly,
        "created_at": plan["created_at"], "tasks": tasks, "days": days,
        "shortfall_minutes": sum(task["estimated_minutes"] for task in tasks if task["scheduled_date"] is None),
    }


def _ics_all_day_event(uid, stamped, start, summary, description=None):
    following_day = start + timedelta(days=1)
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamped}",
        f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
        f"DTEND;VALUE=DATE:{following_day:%Y%m%d}",
        f"SUMMARY:{_escape_ics_text(summary)}",
    ]
    if description is not None:
        lines.append(f"DESCRIPTION:{_escape_ics_text(description)}")
    lines.append("END:VEVENT")
    return lines


def _escape_ics_text(value):
    value = str(value).replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(char for char in value if char in "\n\t" or ord(char) >= 32 and ord(char) != 127)
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _fold_ics_line(line):
    """Fold an ICS content line at the RFC 5545 75-octet limit."""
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
