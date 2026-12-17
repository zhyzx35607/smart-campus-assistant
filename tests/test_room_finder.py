"""教室查询接口冒烟测试：覆盖本人课程冲突和可用地点筛选。"""

from fastapi.testclient import TestClient

from server.main import create_app
from smart_campus_assistant.room_finder import find_available_rooms


def test_find_available_rooms_filters_by_minimum_capacity():
    rooms = [
        {"name": "Small", "capacity": 19},
        {"name": "Enough", "capacity": 20},
        {"name": "Unknown"},
    ]
    query = (rooms, [], "2026-11-04", "09:00", "10:00")

    assert [room["name"] for room in find_available_rooms(*query)] == [
        "Small",
        "Enough",
        "Unknown",
    ]
    assert [
        room["name"] for room in find_available_rooms(*query, min_capacity=20)
    ] == ["Enough"]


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
