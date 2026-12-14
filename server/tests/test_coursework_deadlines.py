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


def test_coursework_demo_samples_are_idempotent_editable_persistent_and_selectively_removable(tmp_path):
    database = tmp_path / "coursework-samples.sqlite3"
    student_id = "first-use-001"
    zone = ZoneInfo("Asia/Shanghai")
    today_before_load = datetime.now(zone).date()

    with TestClient(create_app(database)) as client:
        seeded_response = client.post("/api/coursework/demo-samples", json={"student_id": student_id})
        assert seeded_response.status_code == 200
        samples = seeded_response.json()["items"]
        assert len(samples) == 3

        deadlines = {
            item["id"]: datetime.fromisoformat(item["due_at"].replace("Z", "+00:00")).astimezone(zone)
            for item in samples
        }
        offsets = {(deadline.date() - today_before_load).days for deadline in deadlines.values()}
        today_after_load = datetime.now(zone).date()
        assert offsets == {2, 4, 7} or {
            (deadline.date() - today_after_load).days for deadline in deadlines.values()
        } == {2, 4, 7}
        assert {deadline.strftime("%H:%M") for deadline in deadlines.values()} == {"23:59"}

        original_ids = {item["id"] for item in samples}
        sample_to_edit = samples[0]
        edited_due_at = (datetime.now(zone) + timedelta(days=10)).replace(
            hour=9, minute=30, second=0, microsecond=0
        )
        edited = client.patch(
            f"/api/coursework/{sample_to_edit['id']}",
            json=coursework(
                student_id,
                "自定义作业标题",
                sample_to_edit["course"],
                edited_due_at.isoformat(),
                notes="保留这条修改",
            ),
        )
        assert edited.status_code == 200

        same_title_sample = next(item for item in samples if item["id"] != sample_to_edit["id"])
        manual = client.post(
            "/api/coursework",
            json=coursework(
                student_id,
                same_title_sample["title"],
                same_title_sample["course"],
                same_title_sample["due_at"],
                notes="这是手动添加的同名作业",
            ),
        )
        assert manual.status_code == 201
        manual_id = manual.json()["item"]["id"]

    with TestClient(create_app(database)) as restarted:
        repeated_response = restarted.post(
            "/api/coursework/demo-samples", json={"student_id": student_id}
        )
        assert repeated_response.status_code == 200
        repeated_samples = repeated_response.json()["items"]
        assert {item["id"] for item in repeated_samples} == original_ids
        edited_after_restart = next(item for item in repeated_samples if item["id"] == sample_to_edit["id"])
        assert edited_after_restart["title"] == "自定义作业标题"
        assert edited_after_restart["notes"] == "保留这条修改"
        assert edited_after_restart["due_at"] == edited.json()["item"]["due_at"]

        exported = restarted.get("/api/coursework/export", params={"student_id": student_id})
        assert exported.status_code == 200
        for item in repeated_samples:
            event = next(
                block for block in exported.text.split("BEGIN:VEVENT\r\n")[1:]
                if f"UID:coursework-{item['id']}@nebula-campus\r\n" in block
            )
            due_at = datetime.fromisoformat(item["due_at"].replace("Z", "+00:00"))
            expected_ics_time = due_at.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")
            assert f"DTSTART:{expected_ics_time}\r\n" in event

        removed = restarted.delete(
            "/api/coursework/demo-samples", params={"student_id": student_id}
        )
        assert removed.status_code == 200
        assert removed.json() == {"deleted": 3}
        remaining = restarted.get("/api/coursework", params={"student_id": student_id}).json()["items"]
        assert [item["id"] for item in remaining] == [manual_id]
        assert remaining[0]["title"] == same_title_sample["title"]
        assert remaining[0]["notes"] == "这是手动添加的同名作业"
