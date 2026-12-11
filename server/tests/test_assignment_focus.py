from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from server.main import create_app


def _due_in(days):
    return (datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=days)).replace(
        hour=23, minute=30, second=0, microsecond=0
    ).isoformat()


def test_assignment_focus_survives_restart_and_tracks_coursework(tmp_path):
    database = tmp_path / "campus.sqlite3"
    app = create_app(database)
    with TestClient(app) as client:
        assignments = []
        for title, course, days in (
            ("数据报告", "数据素养", 2),
            ("设计草图", "星图设计", 4),
            ("写作提纲", "协作写作", 7),
        ):
            response = client.post("/api/coursework", json={
                "student_id": "demo-001", "title": title, "course": course,
                "due_at": _due_in(days), "notes": "", "submit_url": None,
            })
            assert response.status_code == 201
            assignments.append(response.json()["item"])

        first, second, third = assignments
        assert [item["title"] for item in client.get(
            "/api/assignment-focus", params={"student_id": "demo-001"}
        ).json()["recent_items"]] == ["数据报告", "设计草图", "写作提纲"]

        for item in (first, second):
            response = client.post(
                f"/api/assignment-focus/{item['id']}", json={"student_id": "demo-001"}
            )
            assert response.status_code == 201
        completed = client.patch(
            f"/api/assignment-focus/{first['id']}/completion",
            json={"student_id": "demo-001", "completed": True},
        )
        assert completed.json()["item"]["completed"] is True
        assert client.post(
            f"/api/assignment-focus/{third['id']}", json={"student_id": "demo-002"}
        ).status_code == 404

    with TestClient(create_app(database)) as restarted:
        focus = restarted.get(
            "/api/assignment-focus", params={"student_id": "demo-001"}
        ).json()
        assert [(item["title"], item["completed"]) for item in focus["today_items"]] == [
            ("数据报告", True), ("设计草图", False),
        ]
        assert [item["title"] for item in focus["recent_items"]] == ["写作提纲"]
        assert restarted.delete(
            f"/api/assignment-focus/{second['id']}", params={"student_id": "demo-001"}
        ).json() == {"deleted": True}
        assert [item["title"] for item in restarted.get(
            "/api/assignment-focus", params={"student_id": "demo-001"}
        ).json()["today_items"]] == ["数据报告"]
