"""按真实课程日历计算空档，并保存学生自习计划。"""

from dataclasses import asdict
from datetime import date, timedelta

from fastapi import HTTPException

from smart_campus_assistant.course_calendar_export import expand_course_events
from smart_campus_assistant.study_gap_planner import (
    StudyPlan,
    check_conflicts,
    find_free_slots,
)

from .course_calendar import get_course_calendar


def list_plans(db, student_id, start_date=None, end_date=None):
    first = start_date or date.today()
    last = end_date or first
    if first > last:
        raise HTTPException(422, "结束日期不能早于开始日期。")

    events = _calendar_events(db, student_id)
    rows = db.execute(
        "SELECT * FROM study_gap_plans WHERE student_id = ? AND date BETWEEN ? AND ? "
        "ORDER BY date, start, id",
        (student_id, first.isoformat(), last.isoformat()),
    ).fetchall()
    plans = [_study_plan(row) for row in rows]
    conflicts_by_plan = {
        plan.id: [asdict(conflict) for conflict in check_conflicts(plan, events, plans)]
        for plan in plans
    }
    items = [_item(row, conflicts_by_plan[str(row["id"])]) for row in rows]
    events_by_date = {}
    plans_by_date = {}
    for event in events:
        if first <= event.date <= last:
            events_by_date.setdefault(event.date, []).append(event)
    for plan in plans:
        plans_by_date.setdefault(plan.date, []).append(plan)

    days = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        classes = events_by_date.get(day, [])
        day_plans = plans_by_date.get(day, [])
        days.append({
            "date": day.isoformat(),
            "classes": [
                {"course": event.course, "start": event.start, "end": event.end, "room": event.room}
                for event in classes
            ],
            "plans": [
                {
                    "id": item.id,
                    "task": item.task,
                    "date": item.date.isoformat(),
                    "start": item.start,
                    "end": item.end,
                    "conflicts": conflicts_by_plan[item.id],
                }
                for item in day_plans
            ],
            "free_slots": [
                {"date": slot.date.isoformat(), "start": slot.start, "end": slot.end,
                 "duration_minutes": slot.duration_minutes}
                for slot in find_free_slots(classes, day, plans=day_plans)
            ],
        })

    return {"items": items, "days": days}


def create_plan(db, args):
    events = _calendar_events(db, args.student_id)
    existing = _plans_for_day(db, args.student_id, args.date)
    candidate = StudyPlan(args.task, args.date, args.start, args.end, id="new")
    conflicts = check_conflicts(candidate, events, existing)
    cursor = db.execute(
        "INSERT INTO study_gap_plans (student_id, task, date, start, end) VALUES (?, ?, ?, ?, ?)",
        (args.student_id, args.task, args.date.isoformat(), args.start, args.end),
    )
    row = db.execute("SELECT * FROM study_gap_plans WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return {"item": _item(row), "conflicts": [asdict(conflict) for conflict in conflicts]}


def update_plan(db, plan_id, args):
    row = _owned_plan(db, plan_id, args.student_id)
    changes = args.model_dump(exclude_unset=True, exclude={"student_id"})
    task = changes.get("task", row["task"])
    plan_date = changes.get("date", date.fromisoformat(row["date"]))
    start = changes.get("start", row["start"])
    end = changes.get("end", row["end"])
    if start >= end:
        raise HTTPException(422, "自习结束时间必须晚于开始时间。")
    candidate = StudyPlan(task, plan_date, start, end, id=str(plan_id))
    events = _calendar_events(db, args.student_id)
    conflicts = check_conflicts(candidate, events, _plans_for_day(db, args.student_id, plan_date))

    db.execute(
        "UPDATE study_gap_plans SET task = ?, date = ?, start = ?, end = ?, "
        "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ? AND student_id = ?",
        (task, plan_date.isoformat(), start, end, plan_id, args.student_id),
    )
    updated = db.execute("SELECT * FROM study_gap_plans WHERE id = ?", (plan_id,)).fetchone()
    return {"item": _item(updated), "conflicts": [asdict(conflict) for conflict in conflicts]}


def delete_plan(db, plan_id, student_id):
    _owned_plan(db, plan_id, student_id)
    db.execute("DELETE FROM study_gap_plans WHERE id = ? AND student_id = ?", (plan_id, student_id))
    return {"deleted": True}


def _calendar_events(db, student_id):
    calendar = get_course_calendar(db, student_id)
    if calendar is None:
        raise HTTPException(404, "该学生尚未设置当前学期课表。")
    semester = calendar["semester"]
    return expand_course_events(
        calendar["courses"], semester["start"], semester["end"], calendar["adjustments"]
    )


def _plans_for_day(db, student_id, plan_date):
    rows = db.execute(
        "SELECT * FROM study_gap_plans WHERE student_id = ? AND date = ? ORDER BY start, id",
        (student_id, plan_date.isoformat()),
    ).fetchall()
    return [_study_plan(row) for row in rows]


def _study_plan(row):
    return StudyPlan(row["task"], row["date"], row["start"], row["end"], id=str(row["id"]))


def _item(row, conflicts=None):
    item = {
        "id": row["id"],
        "student_id": row["student_id"],
        "task": row["task"],
        "date": row["date"],
        "start": row["start"],
        "end": row["end"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if conflicts is not None:
        item["conflicts"] = conflicts
    return item


def _owned_plan(db, plan_id, student_id):
    row = db.execute(
        "SELECT * FROM study_gap_plans WHERE id = ? AND student_id = ?",
        (plan_id, student_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "没有找到这条自习计划。")
    return row
