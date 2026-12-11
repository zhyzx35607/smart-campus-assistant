from datetime import date

from fastapi.testclient import TestClient

from server.main import create_app


def test_review_tasks_from_scheduled_exam_are_filterable_and_persist(tmp_path):
    database = tmp_path / "campus.sqlite3"
    review_date = date(2027, 1, 14)

    with TestClient(create_app(database)) as client:
        sources = client.get("/api/study-sessions/sources", params={"student_id": "demo-001"}).json()["items"]
        courses = [source for source in sources if source["source_type"] == "course"]
        exam = next(source for source in sources if source["source_type"] == "scheduled_exam")
        assert len(courses) == len({source["title"] for source in courses})
        assert exam["due_date"] == "2027-01-15"

        created = client.post("/api/study-sessions", json={
            "student_id": "demo-001",
            "source_type": exam["source_type"],
            "source_id": exam["source_id"],
            "tasks": [{"title": "复习重点章节", "date": review_date.isoformat(), "estimated_minutes": 45}],
        })
        assert created.status_code == 201
        task = created.json()["item"]["tasks"][0]
        assert task["date"] == review_date.isoformat()
        assert client.get("/api/study-sessions", params={
            "student_id": "demo-001", "date": review_date.isoformat(),
        }).json()["items"] == [task]
        assert client.get("/api/study-sessions", params={
            "student_id": "demo-001", "date": "2027-01-13",
        }).json()["items"] == []

        completed = client.patch(f"/api/study-sessions/tasks/{task['id']}", json={
            "student_id": "demo-001", "completed": True,
        }).json()["item"]
        assert completed["completed"] is True
        assert completed["completed_at"]

    with TestClient(create_app(database)) as restarted:
        persisted = restarted.get("/api/study-sessions", params={
            "student_id": "demo-001", "date": review_date.isoformat(),
        }).json()["items"]
        assert persisted[0]["completed"] is True
        assert persisted[0]["completed_at"]
