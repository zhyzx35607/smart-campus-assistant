from fastapi.testclient import TestClient

from server.main import create_app


def make_listing(client, title="Discrete Mathematics", course_code="MATH-204", seller_id="demo-001"):
    response = client.post(
        "/api/textbooks",
        json={
            "seller_id": seller_id,
            "title": title,
            "course_code": course_code,
            "isbn": "9780134685991",
            "condition": "good",
            "price": 17.5,
            "pickup_area": "Library entrance",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["item"]


def test_search_by_title_or_course_and_filter_status(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        book = make_listing(client, "Foundations of Biology", "BIO-110")

        title_results = client.get("/api/textbooks", params={"query": "foundations"}).json()["items"]
        course_results = client.get("/api/textbooks", params={"query": "BIO-110", "status": "available"}).json()["items"]

        assert any(item["id"] == book["id"] for item in title_results)
        assert any(item["id"] == book["id"] for item in course_results)
        assert all(item["status"] == "available" for item in course_results)


def test_reservation_actions_enforce_buyer_and_seller_ownership(tmp_path):
    with TestClient(create_app(tmp_path / "campus.sqlite3")) as client:
        book = make_listing(client)
        reservation = client.post(
            f"/api/textbooks/{book['id']}/reservations", json={"buyer_id": "demo-002"}
        ).json()["item"]

        assert reservation["reservation_status"] == "active"
        assert reservation["listing_status"] == "reserved"
        assert client.post(
            f"/api/textbooks/{book['id']}/reservations/{reservation['id']}/cancel",
            json={"buyer_id": "demo-003"},
        ).status_code == 403
        assert client.post(
            f"/api/textbooks/{book['id']}/reservations/{reservation['id']}/release",
            json={"seller_id": "demo-003"},
        ).status_code == 403
        assert client.post(
            f"/api/textbooks/{book['id']}/reservations", json={"buyer_id": "demo-002"}
        ).status_code == 409


def test_buyer_cancellation_reopens_listing_and_persists_status(tmp_path):
    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as client:
        book = make_listing(client)
        reservation = client.post(
            f"/api/textbooks/{book['id']}/reservations", json={"buyer_id": "demo-002"}
        ).json()["item"]
        cancelled = client.post(
            f"/api/textbooks/{book['id']}/reservations/{reservation['id']}/cancel",
            json={"buyer_id": "demo-002"},
        )

        assert cancelled.status_code == 200
        assert cancelled.json()["item"]["reservation_status"] == "cancelled"

    with TestClient(create_app(database)) as restarted:
        assert restarted.get(f"/api/textbooks/{book['id']}").json()["item"]["status"] == "available"
        reservations = restarted.get("/api/textbooks/reservations", params={"student_id": "demo-002"}).json()["items"]
        assert next(item for item in reservations if item["reservation_id"] == reservation["id"])["reservation_status"] == "cancelled"


def test_confirmed_handover_marks_sold_and_survives_app_restart(tmp_path):
    database = tmp_path / "campus.sqlite3"
    with TestClient(create_app(database)) as client:
        book = make_listing(client, "Intro to Ecology", "BIO-205")
        reservation = client.post(
            f"/api/textbooks/{book['id']}/reservations", json={"buyer_id": "demo-002"}
        ).json()["item"]
        completed = client.post(
            f"/api/textbooks/{book['id']}/reservations/{reservation['id']}/confirm",
            json={"seller_id": "demo-001"},
        )

        assert completed.status_code == 200
        assert completed.json()["item"]["reservation_status"] == "completed"
        assert "Library entrance" in completed.json()["item"]["handover_summary"]

    with TestClient(create_app(database)) as restarted:
        detail = restarted.get(f"/api/textbooks/{book['id']}").json()["item"]
        assert detail["status"] == "sold"
        assert detail["handover"]["status"] == "completed"
        assert detail["handover"]["buyer_id"] == "demo-002"
        assert restarted.get(
            "/api/textbooks", params={"status": "sold", "query": "BIO-205"}
        ).json()["items"][0]["id"] == book["id"]
