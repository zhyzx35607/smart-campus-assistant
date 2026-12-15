def _room_finder(client, student_id, **filters):
    return client.get("/api/room-finder", params={
        "student_id": student_id,
        "date": "2026-09-07",
        "start": "11:00",
        "end": "12:00",
        **filters,
    })


def test_room_finder_reports_seeded_timetable_available(client):
    response = _room_finder(client, "demo-001")

    assert response.status_code == 200
    assert response.json()["timetable_available"] is True
    assert response.json()["items"]
    assert response.json()["conflicts"] == []


def test_room_finder_reports_missing_timetable_unavailable(client):
    response = _room_finder(client, "missing-student")

    assert response.status_code == 200
    assert response.json() == {
        "date": "2026-09-07",
        "start": "11:00",
        "end": "12:00",
        "timetable_available": False,
        "conflicts": [],
        "items": [],
    }


def test_room_finder_distinguishes_no_matches_from_missing_timetable(client):
    response = _room_finder(client, "demo-001", campus="不存在的示范校区")

    assert response.status_code == 200
    assert response.json()["timetable_available"] is True
    assert response.json()["items"] == []
    assert response.json()["conflicts"] == []


def test_room_finder_accepts_empty_timetable_with_semester_record(client):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("empty-schedule", "测试学期", "2026-09-07", "2026-12-25", "Asia/Shanghai"),
        )

    response = _room_finder(client, "empty-schedule")

    assert response.status_code == 200
    assert response.json()["timetable_available"] is True
    assert response.json()["items"]
