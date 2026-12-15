from datetime import date, timedelta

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


def _unfold_ics(content):
    return content.replace("\r\n ", "").split("\r\n")


def test_favorite_events_export_as_localized_ics_with_stable_uids(client):
    items = _events(client)
    first_id = items[0]["id"]
    second_id = items[1]["id"]
    for event_id in (first_id, second_id):
        assert client.post(
            f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
        ).status_code == 200
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "UPDATE campus_events SET registration_info = ? WHERE id = ?",
            ("报名链接 https://events.example.edu/register?event=1。", first_id),
        )

    response = client.get(
        "/api/campus-events/favorites/export",
        params=[
            ("student_id", "demo-001"),
            ("event_ids", str(first_id)),
            ("event_ids", str(first_id)),
            ("event_ids", str(second_id)),
            ("time_zone", "Asia/Shanghai"),
        ],
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert response.headers["content-disposition"].endswith('filename="campus-event-favorites.ics"')
    assert response.headers["x-exported-count"] == "2"
    lines = _unfold_ics(response.text)
    assert f"UID:campus-event-{first_id}@nebula-campus" in lines
    assert f"UID:campus-event-{second_id}@nebula-campus" in lines
    assert f"UID:campus-event-{items[2]['id']}@nebula-campus" not in lines
    assert f"DTSTART;TZID=Asia/Shanghai:{items[0]['date'].replace('-', '')}T160000" in lines
    assert f"DTEND;TZID=Asia/Shanghai:{items[0]['date'].replace('-', '')}T190000" in lines
    assert "SUMMARY:星图社团体验市集" in lines
    assert "LOCATION:星图广场" in lines
    assert "URL:https://events.example.edu/register?event=1" in lines
    description = next(line for line in lines if line.startswith("DESCRIPTION:"))
    assert "认识校园社团" in description
    assert "报名链接 https://events.example.edu/register?event=1。" in description

    with client.app.state.store.connection(write=True) as db:
        db.execute("UPDATE campus_events SET title = ? WHERE id = ?", ("标题已修改", first_id))
    changed = client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [first_id]},
    )
    assert changed.headers["x-exported-count"] == "1"
    assert f"UID:campus-event-{first_id}@nebula-campus" in _unfold_ics(changed.text)


def test_favorite_events_with_undetermined_times_export_as_all_day(client):
    event_id = _events(client)[0]["id"]
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "UPDATE campus_events SET start_time = '', end_time = '' WHERE id = ?",
            (event_id,),
        )
    event = next(item for item in _events(client) if item["id"] == event_id)
    assert event["time_undetermined"] is True
    assert client.post(
        f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
    ).status_code == 200

    response = client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [event_id]},
    )
    assert response.status_code == 200
    lines = _unfold_ics(response.text)
    assert f"UID:campus-event-{event_id}@nebula-campus" in lines
    event_date = date.fromisoformat(event["date"])
    assert f"DTSTART;VALUE=DATE:{event_date:%Y%m%d}" in lines
    assert f"DTEND;VALUE=DATE:{event_date + timedelta(days=1):%Y%m%d}" in lines
    assert any("活动时间尚未确定" in line for line in lines if line.startswith("DESCRIPTION:"))
    assert response.headers["x-exported-count"] == "1"


def test_favorite_event_export_handles_events_crossing_midnight(client):
    event_id = _events(client)[0]["id"]
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "UPDATE campus_events SET start_time = ?, end_time = ? WHERE id = ?",
            ("23:30", "01:00", event_id),
        )
    assert client.post(
        f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
    ).status_code == 200

    response = client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [event_id]},
    )
    assert response.status_code == 200
    event = next(item for item in _events(client) if item["id"] == event_id)
    event_date = date.fromisoformat(event["date"])
    lines = _unfold_ics(response.text)
    assert f"DTSTART;TZID=Asia/Shanghai:{event_date:%Y%m%d}T233000" in lines
    assert f"DTEND;TZID=Asia/Shanghai:{event_date + timedelta(days=1):%Y%m%d}T010000" in lines
    assert f"UID:campus-event-{event_id}@nebula-campus" in lines
    assert response.headers["x-exported-count"] == "1"


def test_favorite_event_export_is_student_scoped_and_unfavorite_removes_event(client):
    first_id, second_id = [item["id"] for item in _events(client)[:2]]
    assert client.post(
        f"/api/campus-events/{first_id}/favorite", json={"student_id": "demo-001"}
    ).status_code == 200
    assert client.post(
        f"/api/campus-events/{second_id}/favorite", json={"student_id": "demo-002"}
    ).status_code == 200

    own_export = client.get(
        "/api/campus-events/favorites/export", params={"student_id": "demo-001"}
    )
    other_export = client.get(
        "/api/campus-events/favorites/export", params={"student_id": "demo-002"}
    )
    assert own_export.status_code == other_export.status_code == 200
    assert own_export.headers["x-exported-count"] == "1"
    assert other_export.headers["x-exported-count"] == "1"
    assert f"UID:campus-event-{first_id}@nebula-campus" in _unfold_ics(own_export.text)
    assert f"UID:campus-event-{second_id}@nebula-campus" not in _unfold_ics(own_export.text)
    assert f"UID:campus-event-{second_id}@nebula-campus" in _unfold_ics(other_export.text)
    assert f"UID:campus-event-{first_id}@nebula-campus" not in _unfold_ics(other_export.text)

    assert client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [first_id, second_id]},
    ).status_code == 404

    assert client.delete(
        f"/api/campus-events/{first_id}/favorite", params={"student_id": "demo-001"}
    ).status_code == 200
    after_unfavorite = client.get(
        "/api/campus-events/favorites/export", params={"student_id": "demo-001"}
    )
    assert after_unfavorite.status_code == 200
    assert after_unfavorite.headers["x-exported-count"] == "0"
    assert f"UID:campus-event-{first_id}@nebula-campus" not in _unfold_ics(after_unfavorite.text)
    assert client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [first_id]},
    ).status_code == 404


def test_favorite_event_export_validates_timezone_and_selected_favorites(client):
    event_id = _events(client)[0]["id"]
    assert client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "time_zone": "No/Such_Zone"},
    ).status_code == 422
    assert client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [event_id]},
    ).status_code == 404
    assert client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [0]},
    ).status_code == 422


def test_favorite_event_export_ignores_malformed_registration_url(client):
    event_id = _events(client)[0]["id"]
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "UPDATE campus_events SET registration_info = ? WHERE id = ?",
            ("报名入口 https://[bad", event_id),
        )
    assert client.post(
        f"/api/campus-events/{event_id}/favorite", json={"student_id": "demo-001"}
    ).status_code == 200

    response = client.get(
        "/api/campus-events/favorites/export",
        params={"student_id": "demo-001", "event_ids": [event_id]},
    )

    assert response.status_code == 200
    assert response.headers["x-exported-count"] == "1"
    lines = _unfold_ics(response.text)
    assert not any(line.startswith("URL:") for line in lines)
    assert any("报名入口 https://[bad" in line for line in lines if line.startswith("DESCRIPTION:"))
