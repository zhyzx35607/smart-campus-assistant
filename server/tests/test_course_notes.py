from fastapi.testclient import TestClient

from server.main import create_app


def test_course_notes_create_filter_edit_reload_and_delete(tmp_path):
    database = tmp_path / "campus.sqlite3"
    application = create_app(database)
    with TestClient(application) as client:
        courses = client.get("/api/course-calendar", params={"student_id": "demo-001"}).json()["courses"]
        assert any(course["title"] == "数据素养" for course in courses)

        created = client.post(
            "/api/course-notes",
            json={
                "student_id": "demo-001",
                "course": "数据素养",
                "title": "缺失值处理",
                "date": "2026-11-03",
                "content": "先统计缺失比例，再选择填补方法。",
            },
        )
        assert created.status_code == 201
        item = created.json()["item"]
        note_id = item["id"]
        assert item["note_date"] == "2026-11-03"

        search = client.get(
            "/api/course-notes",
            params={"student_id": "demo-001", "course": "数据素养", "keyword": "缺失比例"},
        )
        assert [note["id"] for note in search.json()["items"]] == [note_id]
        assert client.get(
            "/api/course-notes",
            params={"student_id": "demo-001", "course": "星图设计"},
        ).json()["items"] == []

        updated = client.patch(
            f"/api/course-notes/{note_id}",
            json={
                "student_id": "demo-001",
                "title": "缺失值复习",
                "date": "2026-11-04",
                "content": "课堂重点是缺失值机制。",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["item"]["title"] == "缺失值复习"
        assert updated.json()["item"]["note_date"] == "2026-11-04"

    with TestClient(create_app(database)) as restarted:
        reopened = restarted.get(
            f"/api/course-notes/{note_id}", params={"student_id": "demo-001"}
        )
        assert reopened.json()["item"]["content"] == "课堂重点是缺失值机制。"
        assert restarted.get(
            "/api/course-notes",
            params={"student_id": "demo-001", "keyword": "缺失值复习"},
        ).json()["items"][0]["id"] == note_id

        assert restarted.delete(
            f"/api/course-notes/{note_id}", params={"student_id": "demo-001"}
        ).json() == {"deleted": True}
        assert restarted.get(
            f"/api/course-notes/{note_id}", params={"student_id": "demo-001"}
        ).status_code == 404
