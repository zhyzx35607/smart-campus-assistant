import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from server.main import create_app
from smart_campus_assistant.coursework_deadlines import (
    classify_deadline,
    normalize_due_at,
    resolve_timezone,
)


def due_after(days, hour=23):
    local = datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=days)
    return local.replace(hour=hour, minute=59, second=0, microsecond=0).isoformat()


def coursework(student_id, title, course, due_at, **overrides):
    return {
        "student_id": student_id,
        "title": title,
        "course": course,
        "due_at": due_at,
        "notes": "",
        "submit_url": None,
        **overrides,
    }


def test_deadline_timezone_and_group_boundaries():
    zone = resolve_timezone("Asia/Shanghai")
    now = datetime(2026, 12, 8, 10, tzinfo=zone)
    assert normalize_due_at(datetime(2026, 12, 8, 20, tzinfo=zone)) == "2026-12-08T12:00:00Z"
    assert classify_deadline("2026-12-08T11:00:00Z", now=now, time_zone=zone) == "today"
    assert classify_deadline("2026-12-15T15:59:00Z", now=now, time_zone=zone) == "upcoming"
    assert classify_deadline("2026-12-08T01:59:00Z", now=now, time_zone=zone) == "overdue"
    assert classify_deadline("2026-12-15T16:00:00Z", now=now, time_zone=zone) == "later"
    assert classify_deadline("2026-12-08T01:59:00Z", now=now, time_zone=zone, completed=True) == "completed"


def test_deadline_classification_requires_timezone_offsets():
    zone = resolve_timezone("Asia/Shanghai")
    aware_now = datetime(2026, 12, 8, 10, tzinfo=zone)
    with pytest.raises(ValueError, match="当前时间必须包含时区偏移"):
        classify_deadline("2026-12-08T11:00:00+00:00", now=datetime(2026, 12, 8, 10), time_zone=zone)
    with pytest.raises(ValueError, match="截止时间必须包含时区偏移"):
        classify_deadline("2026-12-08T11:00:00", now=aware_now, time_zone=zone)


def test_coursework_crud_filter_completion_and_restart(client, tmp_path):
    today = due_after(0)
    upcoming = due_after(3)
    overdue = due_after(-1)
    first = client.post(
        "/api/coursework",
        json=coursework("demo-001", "阅读报告", "数据素养", today, submit_url="https://submit.example/report"),
    )
    second = client.post(
        "/api/coursework", json=coursework("demo-001", "数据实验", "数据素养", upcoming, notes="上传 PDF")
    )
    other_course = client.post(
        "/api/coursework", json=coursework("demo-001", "短评", "星图设计", overdue)
    )
    assert (first.status_code, second.status_code, other_course.status_code) == (201, 201, 201)
    assert first.json()["item"]["due_at"].endswith("Z")
    assert first.json()["item"]["due_group"] == "today"
    assert second.json()["item"]["due_group"] == "upcoming"
    assert other_course.json()["item"]["due_group"] == "overdue"

    filtered = client.get("/api/coursework", params={"student_id": "demo-001", "course": "数据素养"})
    assert [item["title"] for item in filtered.json()["items"]] == ["阅读报告", "数据实验"]
    assert client.get("/api/coursework", params={"student_id": "demo-002"}).json()["items"] == []
    item_id = first.json()["item"]["id"]
    assert client.patch(
        f"/api/coursework/{item_id}",
        json=coursework("demo-001", "阅读报告（修订）", "数据素养", today, notes="补充说明",
                        submit_url="https://submit.example/revised"),
    ).json()["item"]["notes"] == "补充说明"
    assert client.patch(
        f"/api/coursework/{item_id}/completion", json={"student_id": "demo-001", "completed": True}
    ).json()["item"]["due_group"] == "completed"
    assert client.patch(
        f"/api/coursework/{item_id}/completion", json={"student_id": "demo-001", "completed": True}
    ).json()["item"]["completed_at"]
    overdue_id = other_course.json()["item"]["id"]
    assert client.patch(
        f"/api/coursework/{overdue_id}/completion", json={"student_id": "demo-001", "completed": True}
    ).json()["item"]["due_group"] == "completed"

    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as restarted:
        persisted = restarted.get("/api/coursework", params={"student_id": "demo-001"}).json()["items"]
        done = next(item for item in persisted if item["id"] == item_id)
        assert done["completed"] is True
        assert done["submit_url"] == "https://submit.example/revised"
        assert restarted.patch(
            f"/api/coursework/{item_id}",
            json=coursework("demo-002", "越权修改", "数据素养", today),
        ).status_code == 404
        assert restarted.delete(
            f"/api/coursework/{item_id}", params={"student_id": "demo-002"}
        ).status_code == 404
        still_owned = restarted.get("/api/coursework", params={"student_id": "demo-001"}).json()["items"]
        assert item_id in {item["id"] for item in still_owned}
        expired_done = next(item for item in persisted if item["id"] == overdue_id)
        assert expired_done["completed"] is True
        reopened_expired = restarted.patch(
            f"/api/coursework/{overdue_id}/completion", json={"student_id": "demo-001", "completed": False}
        ).json()["item"]
        assert reopened_expired["due_group"] == "overdue"
        reopened = restarted.patch(
            f"/api/coursework/{item_id}/completion", json={"student_id": "demo-001", "completed": False}
        ).json()["item"]
        assert reopened["due_group"] == "today"
        assert reopened["completed_at"] is None
        assert restarted.get(
            "/api/coursework", params={"student_id": "demo-001", "time_zone": "Not/AZone"}
        ).status_code == 422
        assert restarted.patch(
            f"/api/coursework/{item_id}/completion", json={"student_id": "demo-002", "completed": False}
        ).status_code == 404
        assert restarted.delete(
            f"/api/coursework/{item_id}", params={"student_id": "demo-001"}
        ).json() == {"deleted": True}
        remaining = restarted.get("/api/coursework", params={"student_id": "demo-001"}).json()["items"]
        assert item_id not in {item["id"] for item in remaining}
        assert {item["id"] for item in remaining} == {overdue_id, second.json()["item"]["id"]}


def test_coursework_requires_zoned_deadline_and_safe_submission_link(client):
    naive = client.post(
        "/api/coursework", json=coursework("demo-001", "作业", "数据素养", "2026-12-08T12:00")
    )
    assert naive.status_code == 422
    unsafe = client.post(
        "/api/coursework",
        json=coursework("demo-001", "作业", "数据素养", due_after(1), submit_url="javascript:alert(1)"),
    )
    assert unsafe.status_code == 422


def test_coursework_requires_a_course_in_the_students_schedule(client):
    due_at = due_after(1)
    invalid = client.post(
        "/api/coursework",
        json=coursework("demo-001", "作业", "其他学生的课程", due_at),
    )
    assert invalid.status_code == 422

    created = client.post(
        "/api/coursework",
        json=coursework("demo-001", "作业", "数据素养", due_at),
    )
    item_id = created.json()["item"]["id"]
    edited = client.patch(
        f"/api/coursework/{item_id}",
        json=coursework("demo-001", "作业", "其他学生的课程", due_at),
    )
    assert edited.status_code == 422
    assert client.get("/api/coursework", params={"student_id": "demo-001"}).json()["items"][0]["course"] == "数据素养"


def test_coursework_calendar_export_filters_course_and_adds_reminders(client):
    due_at = due_after(2)
    client.post(
        "/api/coursework",
        json=coursework("demo-001", "报告, 第一版", "数据素养", due_at, notes="提交最终版"),
    )
    completed = client.post(
        "/api/coursework",
        json=coursework("demo-001", "已完成报告", "数据素养", due_at),
    ).json()["item"]
    client.patch(
        f"/api/coursework/{completed['id']}/completion",
        json={"student_id": "demo-001", "completed": True},
    )
    client.post(
        "/api/coursework",
        json=coursework("demo-001", "另一门课实验", "星图设计", due_at),
    )

    response = client.get(
        "/api/coursework/export",
        params={"student_id": "demo-001", "course": "数据素养", "reminder_minutes": 30},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert "attachment; filename=\"coursework-deadlines.ics\"" in response.headers["content-disposition"]
    assert response.text.endswith("\r\n")
    assert "SUMMARY:作业截止：报告\\, 第一版" in response.text
    assert "DESCRIPTION:课程：数据素养\\n提交最终版" in response.text
    assert "TRIGGER:-PT30M" in response.text
    assert "另一门课实验" not in response.text
    all_coursework = client.get(
        "/api/coursework/export",
        params={"student_id": "demo-001", "course": "数据素养", "include_completed": True},
    )
    assert all_coursework.text.count("BEGIN:VEVENT") == 2
    assert client.get(
        "/api/coursework/export",
        params={"student_id": "demo-001", "course": "数据素养"},
    ).text.count("BEGIN:VEVENT") == 1


def test_coursework_without_deadline_and_legacy_migration(tmp_path):
    database = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database) as db:
        db.execute(
            """CREATE TABLE coursework_deadlines (
                id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, title TEXT NOT NULL,
                course TEXT NOT NULL, due_at TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                submit_url TEXT, completed INTEGER NOT NULL DEFAULT 0, completed_at TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )"""
        )
        db.execute(
            "INSERT INTO coursework_deadlines VALUES "
            "(1, 'demo-001', '旧作业', '数据素养', '2099-06-01T12:00:00Z', '', NULL, "
            "0, NULL, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        db.execute(
            """CREATE TABLE assignment_focus (
                student_id TEXT NOT NULL,
                coursework_id INTEGER NOT NULL REFERENCES coursework_deadlines(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                PRIMARY KEY (student_id, coursework_id)
            )"""
        )
        db.execute(
            "INSERT INTO assignment_focus VALUES ('demo-001', 1, '2026-01-01T00:00:00Z')"
        )

    with TestClient(create_app(database)) as migrated:
        existing = migrated.get(
            "/api/coursework", params={"student_id": "demo-001"}
        ).json()["items"]
        assert [item["title"] for item in existing] == ["旧作业"]
        assert migrated.get(
            "/api/assignment-focus", params={"student_id": "demo-001"}
        ).json()["today_items"][0]["title"] == "旧作业"

        created = migrated.post(
            "/api/coursework",
            json=coursework("demo-001", "无截止作业", "数据素养", None),
        )
        assert created.status_code == 201
        unscheduled = created.json()["item"]
        assert unscheduled["due_at"] is None
        assert unscheduled["due_group"] == "unscheduled"
        assert [item["title"] for item in migrated.get(
            "/api/coursework", params={"student_id": "demo-001"}
        ).json()["items"]] == ["旧作业", "无截止作业"]

        edited = migrated.patch(
            f"/api/coursework/{existing[0]['id']}",
            json=coursework("demo-001", "旧作业", "数据素养", None),
        )
        assert edited.json()["item"]["due_at"] is None
        dated = migrated.get(
            "/api/coursework",
            params={"student_id": "demo-001", "due_from": "2099-06-01"},
        ).json()["items"]
        assert dated == []

        calendar = migrated.get(
            "/api/coursework/export", params={"student_id": "demo-001", "include_completed": True}
        )
        assert calendar.text.count("BEGIN:VEVENT") == 0

    with sqlite3.connect(database) as db:
        due_column = next(row for row in db.execute(
            "PRAGMA table_info(coursework_deadlines)"
        ) if row[1] == "due_at")
        assert due_column[3] == 0
        assert db.execute("SELECT COUNT(*) FROM assignment_focus").fetchone()[0] == 1
