import pytest

from server import room_finder_api


@pytest.mark.parametrize(("extra_params", "expected_capacity"), [({}, None), ({"min_capacity": 30}, 30)])
def test_room_finder_forwards_optional_min_capacity(
    client, monkeypatch, extra_params, expected_capacity
):
    calls = []

    def fake_find_available_rooms(*args, **kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(room_finder_api, "find_available_rooms", fake_find_available_rooms)
    params = {
        "student_id": "capacity-test",
        "date": "2026-12-20",
        "start": "10:00",
        "end": "11:00",
        **extra_params,
    }

    response = client.get("/api/room-finder", params=params)

    assert response.status_code == 200
    assert calls[0]["min_capacity"] == expected_capacity


@pytest.mark.parametrize("min_capacity", [0, 1001, "2.5"])
def test_room_finder_rejects_invalid_min_capacity(client, min_capacity):
    response = client.get("/api/room-finder", params={
        "student_id": "capacity-test",
        "date": "2026-12-20",
        "start": "10:00",
        "end": "11:00",
        "min_capacity": min_capacity,
    })

    assert response.status_code == 422
