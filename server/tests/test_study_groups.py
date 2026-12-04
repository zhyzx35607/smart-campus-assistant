from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from server.main import create_app


def create_session(client, *, capacity=2, starts_at=None):
    return client.post(
        "/api/study-groups",
        json={
            "student_id": "demo-001",
            "course": "BIO-110 Ecology",
            "starts_at": starts_at or (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "location": "Library room 2",
            "capacity": capacity,
            "note": "Bring the field guide",
        },
    )


def test_create_search_join_and_leave_persist_membership(tmp_path):
    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as client:
        created = create_session(client)
        assert created.status_code == 201
        session = created.json()["item"]
        assert session["participant_count"] == 1
        assert session["joined_by_me"] is True
        assert session["status"] == "open"

        joined = client.post(
            f"/api/study-groups/{session['id']}/members", json={"student_id": "demo-002"}
        ).json()["item"]
        assert joined["participant_count"] == 2
        assert joined["joined_by_me"] is True
        assert joined["status"] == "full"

        results = client.get(
            "/api/study-groups", params={"student_id": "demo-002", "query": "bio-110"}
        ).json()["items"]
        assert results[0]["id"] == session["id"]
        assert results[0]["joined_by_me"] is True

    with TestClient(create_app(database)) as restarted:
        joined = restarted.get(
            "/api/study-groups", params={"student_id": "demo-002", "query": "bio-110"}
        ).json()["items"][0]
        assert joined["participant_count"] == 2
        assert joined["joined_by_me"] is True

        left = restarted.post(
            f"/api/study-groups/{session['id']}/leave", json={"student_id": "demo-002"}
        ).json()["item"]
        assert left["participant_count"] == 1
        assert left["joined_by_me"] is False
        assert left["status"] == "open"

        result = restarted.get(
            "/api/study-groups", params={"student_id": "demo-001", "query": "room 2"}
        ).json()["items"][0]
        assert result["participant_count"] == 1
        assert result["joined_by_me"] is True


def test_full_session_rejects_additional_member(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        session = create_session(client).json()["item"]
        assert client.post(
            f"/api/study-groups/{session['id']}/members", json={"student_id": "demo-002"}
        ).status_code == 200
        assert client.post(
            f"/api/study-groups/{session['id']}/members", json={"student_id": "demo-003"}
        ).status_code == 409


def test_session_time_must_be_future_and_timezone_aware(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
        assert create_session(client, starts_at=past).status_code == 422
        local_time = (datetime.now(UTC) + timedelta(days=2)).replace(tzinfo=None).isoformat()
        assert create_session(client, starts_at=local_time).status_code == 422
