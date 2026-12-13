import sqlite3
from datetime import date, timedelta


def study_plan(student_id, exam_date, minutes=60, weekly=None):
    weekly = weekly or [0] * 7
    if not any(weekly):
        weekly[date.today().weekday()] = minutes
        weekly[(date.today().weekday() + 1) % 7] = minutes
    return {
        "student_id": student_id,
        "course": "数据结构",
        "exam_date": exam_date.isoformat(),
        "weekly_availability": weekly,
        "chapters": [
            {"name": "第一章", "estimated_minutes": minutes},
            {"name": "第二章", "estimated_minutes": minutes},
        ],
    }


def test_exam_plans_are_independent_persist_and_reschedule_pending_work(client, tmp_path):
    first_date = date.today() + timedelta(days=5)
    second_date = date.today() + timedelta(days=9)
    first = client.post("/api/exam-study-plans", json=study_plan("demo-001", first_date)).json()["item"]
    second = client.post("/api/exam-study-plans", json=study_plan("demo-002", second_date)).json()["item"]
    assert first["exam_date"] == first_date.isoformat()
    assert second["exam_date"] == second_date.isoformat()
    for plan in (first, second):
        assert all(task["scheduled_date"] < plan["exam_date"] for task in plan["tasks"])
        assert all(day["planned_minutes"] <= day["available_minutes"] for day in plan["days"])

    completed = first["tasks"][0]
    pending = first["tasks"][1]
    marked = client.patch(
        f"/api/exam-study-plans/{first['id']}/tasks/{completed['id']}",
        json={"student_id": "demo-001", "completed": True},
    ).json()["item"]
    completed_at = next(task["completed_at"] for task in marked["tasks"] if task["id"] == completed["id"])
    marked_again = client.patch(
        f"/api/exam-study-plans/{first['id']}/tasks/{completed['id']}",
        json={"student_id": "demo-001", "completed": True},
    ).json()["item"]
    assert next(task["completed_at"] for task in marked_again["tasks"] if task["id"] == completed["id"]) == completed_at
    database = tmp_path / "campus.sqlite3"
    with sqlite3.connect(database) as db:
        db.execute("UPDATE exam_study_tasks SET scheduled_date = ? WHERE id = ?",
                   ((date.today() - timedelta(days=1)).isoformat(), pending["id"]))

    rescheduled = client.post(
        f"/api/exam-study-plans/{first['id']}/reschedule", json={"student_id": "demo-001"}
    ).json()["item"]
    done_after = next(task for task in rescheduled["tasks"] if task["id"] == completed["id"])
    assert done_after["completed"] is True
    assert done_after["completed_at"] == completed_at
    assert all(task["scheduled_date"] >= date.today().isoformat() for task in rescheduled["tasks"] if not task["completed"])
    assert all(day["planned_minutes"] <= day["available_minutes"] for day in rescheduled["days"])
    assert len(client.get("/api/exam-study-plans", params={"student_id": "demo-001"}).json()["items"]) == 1
    assert len(client.get("/api/exam-study-plans", params={"student_id": "demo-002"}).json()["items"]) == 1


def test_shortfall_is_explicit_and_manual_moves_respect_daily_capacity(client):
    today = date.today()
    weekly = [0] * 7
    weekly[today.weekday()] = 30
    created = client.post(
        "/api/exam-study-plans",
        json=study_plan("demo-001", today + timedelta(days=2), minutes=90, weekly=weekly),
    )
    assert created.status_code == 201
    plan = created.json()["item"]
    assert plan["shortfall_minutes"] == 150
    assert all(day["planned_minutes"] <= day["available_minutes"] for day in plan["days"])
    unscheduled = next(task for task in plan["tasks"] if task["scheduled_date"] is None)
    rejected = client.patch(
        f"/api/exam-study-plans/{plan['id']}/tasks/{unscheduled['id']}/date",
        json={"student_id": "demo-001", "scheduled_date": today.isoformat()},
    )
    assert rejected.status_code == 409
    assert "可用时间不足" in rejected.json()["detail"]

    expanded = [0] * 7
    expanded[today.weekday()] = 120
    expanded[(today.weekday() + 1) % 7] = 60
    updated = client.patch(
        f"/api/exam-study-plans/{plan['id']}",
        json={"student_id": "demo-001", "weekly_availability": expanded},
    ).json()["item"]
    assert updated["shortfall_minutes"] == 0
    assert all(task["scheduled_date"] for task in updated["tasks"])
    assert all(day["planned_minutes"] <= day["available_minutes"] for day in updated["days"])


def test_exam_plan_export_contains_all_day_exam_and_review_events_for_owner_only(client):
    exam_date = date.today() + timedelta(days=5)
    created = client.post(
        "/api/exam-study-plans",
        json=study_plan("demo-001", exam_date),
    )
    assert created.status_code == 201
    plan = created.json()["item"]

    exported = client.get(
        f"/api/exam-study-plans/{plan['id']}/export",
        params={"student_id": "demo-001"},
    )
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/calendar")
    assert exported.headers["content-disposition"] == (
        f'attachment; filename="exam-study-plan-{plan["id"]}.ics"'
    )
    calendar = exported.text
    assert "BEGIN:VCALENDAR" in calendar
    assert "DTSTART;VALUE=DATE:" + exam_date.strftime("%Y%m%d") in calendar
    assert "SUMMARY:数据结构 考试" in calendar
    for task in plan["tasks"]:
        assert f"SUMMARY:复习：{task['chapter']}" in calendar
        assert "DTSTART;VALUE=DATE:" + task["scheduled_date"].replace("-", "") in calendar

    denied = client.get(
        f"/api/exam-study-plans/{plan['id']}/export",
        params={"student_id": "demo-002"},
    )
    assert denied.status_code == 404
