from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from server.main import create_app

DEMO = "demo-001"


@pytest.mark.parametrize("weekday", range(1, 8))
def test_schedule_filters_weekday(client, weekday):
    response = client.post("/api/tools/query_course_schedule",
                           json={"student_id": DEMO, "weekday": weekday})
    assert response.status_code == 200
    assert all(item["weekday"] == weekday for item in response.json()["items"])


@pytest.mark.parametrize(("kind", "title"), [("course", "课程"), ("exam", "期末考")])
def test_schedule_filters_kind(client, kind, title):
    response = client.post("/api/tools/query_course_schedule", json={"student_id": DEMO, "kind": kind})
    assert response.status_code == 200
    assert response.json()["items"]
    if kind == "exam":
        assert all((title in item["title"]) for item in response.json()["items"])
    else:
        assert all(item["kind"] == kind for item in response.json()["items"])


@pytest.mark.parametrize(("weekday", "expected"), [(1, 1), (2, 1), (3, 1), (4, 0), (5, 1), (6, 0), (7, 0)])
def test_schedule_has_seeded_courses(client, weekday, expected):
    items = client.post("/api/tools/query_course_schedule",
                        json={"student_id": DEMO, "weekday": weekday, "kind": "course"}).json()["items"]
    assert len(items) == expected


@pytest.mark.parametrize(("capacity", "expected"), [(1, 3), (28, 3), (36, 3), (48, 2), (60, 1), (100, 0)])
def test_classroom_capacity_filter(client, capacity, expected):
    response = client.post("/api/tools/find_empty_classrooms", json={
        "date": "2027-03-01", "start": "09:00", "end": "10:00", "capacity": capacity,
    })
    assert response.status_code == 200
    assert len(response.json()["items"]) == expected


@pytest.mark.parametrize(("start", "end", "status"), [
    ("09:00", "10:00", 200),
    ("09:30", "10:30", 200),
    ("09:00", "09:30", 200),
    ("08:59", "09:31", 200),
])
def test_classroom_date_and_interval_inputs(client, start, end, status):
    response = client.post("/api/tools/find_empty_classrooms",
                           json={"date": "2027-03-01", "start": start, "end": end})
    assert response.status_code == status


@pytest.mark.parametrize(("start", "end"), [
    ("24:00", "25:00"), ("12:61", "13:00"), ("10:00", "09:00"), ("10:00", "10:00"),
])
def test_classroom_invalid_intervals_rejected(client, start, end):
    response = client.post("/api/tools/find_empty_classrooms",
                           json={"date": "2027-03-01", "start": start, "end": end})
    assert response.status_code == 422


def test_classroom_busy_slot(client):
    args = {"date": "2027-03-01", "start": "09:00", "end": "10:00"}
    items = client.post("/api/tools/find_empty_classrooms", json=args).json()["items"]
    assert all(item["id"] != "orbit-101" for item in items)


def test_classroom_capacity_and_building_filters(client):
    args = {"date": "2027-03-01", "start": "12:00", "end": "13:00",
            "capacity": 40, "building": "晨光教学楼"}
    items = client.post("/api/tools/find_empty_classrooms", json=args).json()["items"]
    assert [item["name"] for item in items] == ["201"]


def test_room_list_contains_seeded_rooms(client):
    result = client.post("/api/tools/book_study_room", json={"action": "list", "student_id": DEMO}).json()
    assert len(result["rooms"]) == 2


def test_room_booking_and_versioned_cancel(client):
    data = {"action": "book", "student_id": DEMO, "room_id": "nova-a",
            "date": "2099-07-01", "start": "10:00", "end": "12:00"}
    created = client.post("/api/tools/book_study_room", json=data)
    assert created.status_code == 200
    item = created.json()["item"]
    assert item["version"] == 1 and item["status"] == "booked"
    cancelled = client.post("/api/tools/book_study_room", json={
        "action": "cancel", "student_id": DEMO, "booking_id": item["id"], "version": item["version"],
    })
    assert cancelled.status_code == 200
    assert cancelled.json()["item"]["version"] == 2
    assert cancelled.json()["item"]["status"] == "cancelled"


def test_room_booking_is_atomic_under_concurrency(tmp_path):
    application = create_app(tmp_path / "race.sqlite3")
    with TestClient(application):
        def reserve(student):
            with TestClient(application) as client:
                return client.post("/api/tools/book_study_room", json={
                    "action": "book", "student_id": student, "room_id": "nova-a",
                    "date": "2099-09-01", "start": "10:00", "end": "11:00",
                }).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(reserve, ("demo-001", "demo-002")))
    assert sorted(responses) == [200, 409]


@pytest.mark.parametrize(("args", "status"), [
    ({"date": "2099-08-01", "start": "10:00", "end": "11:00"}, 422),
    ({"action": "book", "student_id": DEMO, "room_id": "nova-a",
      "date": "2099-08-01", "start": "10:00", "end": "12:01"}, 422),
    ({"action": "book", "student_id": DEMO, "room_id": "missing",
      "date": "2099-08-01", "start": "10:00", "end": "11:00"}, 404),
])
def test_booking_validation_errors(client, args, status):
    response = client.post("/api/tools/book_study_room", json=args)
    assert response.status_code == status


@pytest.mark.parametrize(("query", "status"), [
    (None, "open"), ("蓝色笔记本", None), ("不存在物品", None), (None, "resolved"), ("星形贴纸", "open"),
])
def test_lost_search_filters(client, query, status):
    result = client.post("/api/tools/search_lost_and_found",
                         json={"query": query, "status": status}).json()["items"]
    if status:
        assert all(item["status"] == status for item in result)
    if query == "蓝色笔记本":
        assert result and result[0]["kind"] == "found"
    if query == "不存在物品":
        assert not result


def test_lost_item_post_recommends_match_and_does_not_expose_owner(client):
    result = client.post("/api/tools/post_lost_item", json={
        "action": "post", "student_id": DEMO, "title": "蓝色笔记本",
        "description": "封面有星形贴纸", "location": "星谱图书馆", "kind": "lost",
    })
    assert result.status_code == 200
    data = result.json()
    assert data["recommendations"][0]["title"] == "蓝色笔记本"
    assert "student_id" not in data["item"]


def test_lost_item_claim_and_resolve_state_machine(client):
    created = client.post("/api/tools/post_lost_item", json={
        "student_id": DEMO, "title": "绿色雨伞", "description": "有银色把手",
        "location": "晨光教学楼", "kind": "found",
    }).json()["item"]
    claim = client.post("/api/tools/post_lost_item", json={
        "action": "claim", "student_id": "demo-003", "item_id": created["id"], "version": 1,
    })
    assert claim.status_code == 200
    resolved = client.post("/api/tools/post_lost_item", json={
        "action": "resolve", "student_id": DEMO, "item_id": created["id"], "version": 2,
    })
    assert resolved.status_code == 200
    assert resolved.json()["item"]["status"] == "resolved"
    assert resolved.json()["item"]["version"] == 3


@pytest.mark.parametrize(("action", "student_id", "expected"), [
    ("claim", "demo-002", 403), ("resolve", "demo-003", 403), ("resolve", "demo-002", 409),
])
def test_lost_ownership_and_stale_version(client, action, student_id, expected):
    response = client.post("/api/tools/post_lost_item", json={
        "action": action, "student_id": student_id, "item_id": 1, "version": 1,
    })
    assert response.status_code == expected


def test_tool_allowlist(client):
    assert client.post("/api/tools/shell", json={}).status_code == 404


def test_tool_argument_schema_forbids_extras(client):
    response = client.post("/api/tools/query_course_schedule", json={
        "student_id": DEMO, "admin": True,
    })
    assert response.status_code == 422


def test_unknown_policy_query_refuses(client):
    result = client.post("/api/tools/search_campus_policy", json={"query": "quantum alien engine"})
    assert "没有找到" in result.json()["answer"]
