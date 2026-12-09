from fastapi.testclient import TestClient

from server.main import create_app


def test_week_view_shows_sample_classes_and_free_slots(client):
    response = client.get(
        "/api/study-gap-plans",
        params={"student_id": "demo-001", "start_date": "2026-09-07", "end_date": "2026-09-09"},
    )

    assert response.status_code == 200
    days = {day["date"]: day for day in response.json()["days"]}
    monday = days["2026-09-07"]
    assert monday["classes"][0]["course"] == "数据素养"
    assert {"date": "2026-09-07", "start": "10:30", "end": "22:00", "duration_minutes": 690} in monday[
        "free_slots"
    ]
    assert days["2026-09-09"]["classes"][0]["course"] == "星图设计"


def test_plan_save_edit_reload_and_course_conflicts(tmp_path):
    database = tmp_path / "campus.sqlite3"
    payload = {
        "student_id": "demo-001",
        "task": "复习数据素养",
        "date": "2026-09-07",
        "start": "09:30",
        "end": "10:15",
    }

    with TestClient(create_app(database)) as client:
        created = client.post("/api/study-gap-plans", json=payload)
        assert created.status_code == 201
        plan_id = created.json()["item"]["id"]
        assert created.json()["conflicts"] == [
            {"kind": "课程", "title": "数据素养", "start": "09:00", "end": "10:30"}
        ]

        edited = client.patch(
            f"/api/study-gap-plans/{plan_id}",
            json={"student_id": "demo-001", "start": "10:00", "end": "11:00"},
        )
        assert edited.json()["conflicts"] == [
            {"kind": "课程", "title": "数据素养", "start": "09:00", "end": "10:30"}
        ]

        refreshed = client.get(
            "/api/study-gap-plans",
            params={"student_id": "demo-001", "start_date": "2026-09-07", "end_date": "2026-09-07"},
        ).json()
        assert refreshed["items"][0]["conflicts"] == edited.json()["conflicts"]
        assert refreshed["days"][0]["plans"][0]["conflicts"] == edited.json()["conflicts"]
        assert client.get("/api/study-gap-plans", params={"student_id": "demo-002"}).json()["items"] == []
        assert client.patch(
            f"/api/study-gap-plans/{plan_id}",
            json={"student_id": "demo-002", "task": "无权修改"},
        ).status_code == 404

    with TestClient(create_app(database)) as client:
        reloaded = client.get(
            "/api/study-gap-plans",
            params={"student_id": "demo-001", "start_date": "2026-09-07", "end_date": "2026-09-07"},
        ).json()["items"][0]
        assert reloaded["id"] == plan_id
        assert reloaded["task"] == "复习数据素养"
        assert reloaded["conflicts"] == edited.json()["conflicts"]
