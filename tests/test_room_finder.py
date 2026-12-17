"""教室查询接口冒烟测试：覆盖本人课程冲突和可用地点筛选。"""

from fastapi.testclient import TestClient

from server.main import create_app


def test_room_finder_excludes_a_demo_student_course_conflict(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        response = client.get(
            "/api/room-finder",
            params={
                "student_id": "demo-001",
                "date": "2026-11-04",
                "start": "14:00",
                "end": "15:00",
            },
        )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["items"] == []
    assert any(
        conflict["title"] == "星图设计"
        and conflict["start"] == "14:00"
        and conflict["end"] == "15:30"
        for conflict in result["conflicts"]
    )


def test_room_finder_uses_legacy_schedule_without_semester_metadata(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        with client.app.state.store.connection(write=True) as db:
            db.execute("DELETE FROM course_calendar_terms WHERE student_id = ?", ("demo-001",))

        response = client.get(
            "/api/room-finder",
            params={
                "student_id": "demo-001",
                "date": "2026-11-04",
                "start": "14:00",
                "end": "15:00",
            },
        )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["items"] == []
    assert any(conflict["title"] == "星图设计" for conflict in result["conflicts"])


def test_room_finder_returns_filtered_rooms_and_requested_free_interval(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        response = client.get(
            "/api/room-finder",
            params={
                "student_id": "demo-001",
                "date": "2026-11-04",
                "start": "09:00",
                "end": "10:00",
                "campus": "星轨校区",
                "room_type": "普通教室",
            },
        )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["conflicts"] == []
    assert result["items"]
    assert all(
        room["campus"] == "星轨校区"
        and room["room_type"] == "普通教室"
        and room["building"]
        and room["name"]
        and room["location"]
        and room["available_from"] == "09:00"
        and room["available_until"] == "10:00"
        for room in result["items"]
    )


def test_room_finder_filters_by_minimum_capacity_and_returns_no_matches(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        params = {
            "student_id": "demo-001",
            "date": "2026-11-04",
            "start": "09:00",
            "end": "10:00",
            "min_capacity": 49,
        }
        response = client.get("/api/room-finder", params=params)
        no_match = client.get("/api/room-finder", params={**params, "min_capacity": 61})
        invalid = client.get("/api/room-finder", params={**params, "min_capacity": 0})

    assert response.status_code == 200, response.text
    assert response.json()["items"]
    assert all(room["capacity"] >= 49 for room in response.json()["items"])
    assert no_match.status_code == 200, no_match.text
    assert no_match.json()["items"] == []
    assert invalid.status_code == 422
