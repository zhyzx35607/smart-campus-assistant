from fastapi.testclient import TestClient

from server.main import create_app


def _events(client, student_id="demo-001", **date_range):
    response = client.get(
        "/api/campus-events",
        params={"student_id": student_id, **date_range},
    )
    assert response.status_code == 200
    return response.json()["items"]


def test_campus_events_filter_inclusive_date_ranges_and_sort(client):
    items = _events(client)

    assert len(items) == 3
    assert [item["date"] for item in items] == sorted(item["date"] for item in items)
    assert all(item["is_favorite"] is False for item in items)

    bounded = _events(client, from_date=items[0]["date"], to_date=items[1]["date"])
    assert [item["id"] for item in bounded] == [items[0]["id"], items[1]["id"]]

    one_day = _events(client, from_date=items[1]["date"], to_date=items[1]["date"])
    assert [item["id"] for item in one_day] == [items[1]["id"]]

    before = _events(client, to_date="2000-01-01")
    assert before == []


def test_campus_event_favorites_are_student_scoped_and_idempotent(client):
    event_id = _events(client)[0]["id"]

    favorite = client.post(
        f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
    )
    assert favorite.status_code == 200
    assert favorite.json()["item"]["is_favorite"] is True

    repeated_favorite = client.post(
        f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
    )
    assert repeated_favorite.status_code == 200
    assert repeated_favorite.json()["item"]["is_favorite"] is True

    own_items = _events(client, student_id="demo-001")
    other_items = _events(client, student_id="demo-002")
    assert own_items[0]["is_favorite"] is True
    assert other_items[0]["is_favorite"] is False

    unfavorite = client.delete(
        f"/api/campus-events/{event_id}/favorite", params={"student_id": "demo-001"}
    )
    assert unfavorite.status_code == 200
    assert unfavorite.json()["item"]["is_favorite"] is False

    repeated_unfavorite = client.delete(
        f"/api/campus-events/{event_id}/favorite", params={"student_id": "demo-001"}
    )
    assert repeated_unfavorite.status_code == 200
    assert repeated_unfavorite.json()["item"]["is_favorite"] is False


def test_campus_event_favorites_survive_restart(tmp_path):
    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as client:
        items = _events(client)
        event_id = items[1]["id"]
        assert client.post(
            f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
        ).status_code == 200

    with TestClient(create_app(database)) as restarted:
        own_items = _events(restarted, student_id="demo-001")
        other_items = _events(restarted, student_id="demo-002")
        assert own_items[1]["is_favorite"] is True
        assert other_items[1]["is_favorite"] is False


def test_campus_event_favorites_return_not_found_for_unknown_event(client):
    assert client.post(
        "/api/campus-events/999/favorite", json={"student_id": "demo-001"}
    ).status_code == 404
    assert client.delete(
        "/api/campus-events/999/favorite", params={"student_id": "demo-001"}
    ).status_code == 404


def test_campus_event_query_and_favorite_inputs_are_validated(client):
    assert client.get("/api/campus-events").status_code == 422
    assert client.get(
        "/api/campus-events", params={"student_id": "private id"}
    ).status_code == 422
    assert client.get(
        "/api/campus-events", params={"student_id": "demo-001", "from_date": "not-a-date"}
    ).status_code == 422
    assert client.get("/api/campus-events", params={
        "student_id": "demo-001", "from_date": "2027-01-02", "to_date": "2027-01-01",
    }).status_code == 422
    assert client.post(
        "/api/campus-events/1/favorite", json={"student_id": "private id"}
    ).status_code == 422
    assert client.delete(
        "/api/campus-events/1/favorite", params={"student_id": "private id"}
    ).status_code == 422
