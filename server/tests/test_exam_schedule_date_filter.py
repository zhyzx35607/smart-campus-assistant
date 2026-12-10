from fastapi.testclient import TestClient

from server.main import create_app


def _exam(date, title):
    return {
        "student_id": "demo-001",
        "title": title,
        "date": date,
        "start": "09:00",
        "duration_minutes": 90,
        "location": "明理楼 204",
    }


def test_exam_schedule_can_be_viewed_by_date_and_date_range(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        for day, title in (("2027-01-12", "统计学"), ("2027-01-15", "数据素养"), ("2027-01-18", "程序设计")):
            assert client.post("/api/exam-itinerary", json=_exam(day, title)).status_code == 201

        on_date = client.get("/api/exam-itinerary", params={"student_id": "demo-001", "date": "2027-01-15"})
        assert [item["title"] for item in on_date.json()["items"]] == ["数据素养"]

        span = client.get("/api/exam-itinerary", params={
            "student_id": "demo-001", "from_date": "2027-01-13", "to_date": "2027-01-16",
        })
        assert [item["title"] for item in span.json()["items"]] == ["数据素养"]
        assert client.get("/api/exam-itinerary", params={
            "student_id": "demo-001", "from_date": "2027-01-16", "to_date": "2027-01-13",
        }).status_code == 422
        assert client.get("/api/exam-itinerary", params={
            "student_id": "demo-001", "date": "2027-01-15", "from_date": "2027-01-13",
        }).status_code == 422
