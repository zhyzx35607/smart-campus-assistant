from datetime import date, timedelta

from fastapi.testclient import TestClient

from server.main import create_app


def exam(date, start, duration_minutes, **overrides):
    return {
        "student_id": "demo-001",
        "course": None,
        "title": "实验报告答辩",
        "date": date,
        "start": start,
        "duration_minutes": duration_minutes,
        "location": "星轨教学楼 204",
        "notes": "带校园卡",
        "packing_items": "校园卡\n计算器",
        **overrides,
    }


def test_exam_itinerary_crud_conflicts_ownership_and_restart(tmp_path):
    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as client:
        date = "2027-01-15"
        first = client.post(
            "/api/exam-itinerary",
            json=exam(date, "09:00", 60, course="数据素养", title="期末考试"),
        )
        adjacent = client.post(
            "/api/exam-itinerary",
            json=exam(date, "10:00", 30, title="个人作品陈述"),
        )
        overlapping = client.post(
            "/api/exam-itinerary",
            json=exam(date, "09:30", 60, course="星图设计", title="课程考试"),
        )
        assert (first.status_code, adjacent.status_code, overlapping.status_code) == (201, 201, 201)

        items = client.get("/api/exam-itinerary", params={"student_id": "demo-001"}).json()["items"]
        by_id = {item["id"]: item for item in items}
        first_id = first.json()["item"]["id"]
        adjacent_id = adjacent.json()["item"]["id"]
        overlapping_id = overlapping.json()["item"]["id"]
        assert [item["id"] for item in by_id[first_id]["conflicts_with"]] == [overlapping_id]
        assert [item["id"] for item in by_id[adjacent_id]["conflicts_with"]] == [overlapping_id]
        assert client.get("/api/exam-itinerary", params={"student_id": "demo-002"}).json()["items"] == []

        changed = client.patch(
            f"/api/exam-itinerary/{overlapping_id}",
            json=exam(date, "11:00", 60, course="星图设计", title="课程考试"),
        )
        assert changed.json()["item"]["conflicts_with"] == []
        assert all(
            not item["conflicts_with"]
            for item in client.get("/api/exam-itinerary", params={"student_id": "demo-001"}).json()["items"]
        )
        assert client.patch(
            f"/api/exam-itinerary/{overlapping_id}",
            json=exam(date, "11:00", 60, course="星图设计", title="课程考试", student_id="demo-002"),
        ).status_code == 404

    with TestClient(create_app(database)) as restarted:
        items = restarted.get("/api/exam-itinerary", params={"student_id": "demo-001"}).json()["items"]
        persisted = next(item for item in items if item["id"] == overlapping_id)
        assert persisted["start"] == "11:00"
        assert persisted["packing_items"] == "校园卡\n计算器"
        assert not persisted["conflicts_with"]
        assert restarted.delete(
            f"/api/exam-itinerary/{overlapping_id}", params={"student_id": "demo-001"}
        ).json() == {"deleted": True}


def test_exam_itinerary_requires_course_or_title_and_valid_start(client):
    assert client.post(
        "/api/exam-itinerary", json=exam("2027-01-15", "09:00", 60, title=None)
    ).status_code == 422
    assert client.post(
        "/api/exam-itinerary", json=exam("2027-01-15", "24:00", 60)
    ).status_code == 422


def test_exam_itinerary_returns_sorted_upcoming_candidates_for_home(client):
    today = date.today()
    schedule = [
        (today - timedelta(days=1), "09:00", "已结束"),
        (today + timedelta(days=1), "10:00", "明日第二场"),
        (today + timedelta(days=1), "08:00", "明日第一场"),
        (today + timedelta(days=2), "09:00", "后日考试"),
        (today + timedelta(days=3), "09:00", "第四场未来考试"),
    ]
    ids = {}
    for exam_date, start, title in schedule:
        response = client.post(
            "/api/exam-itinerary",
            json=exam(exam_date.isoformat(), start, 60, title=title),
        )
        assert response.status_code == 201
        ids[title] = response.json()["item"]["id"]

    result = client.get("/api/exam-itinerary", params={"student_id": "demo-001"}).json()

    assert len(result["items"]) == 5
    assert [item["id"] for item in result["upcoming"]] == [
        ids["明日第一场"], ids["明日第二场"], ids["后日考试"], ids["第四场未来考试"],
    ]
