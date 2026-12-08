from datetime import date, timedelta


def publish(client, *, start="10:00", end="10:30"):
    return client.post(
        "/api/office-hours/slots",
        json={
            "instructor_id": "faculty-101",
            "instructor_name": "Dr. Nova",
            "course_code": "CS-201",
            "course_title": "Data Structures",
            "date": (date.today() + timedelta(days=2)).isoformat(),
            "start": start,
            "end": end,
            "location": "Orbit Hall 204",
            "notes": "Bring your assignment draft.",
        },
    )


def test_student_books_cancels_and_releases_slot(client):
    published = publish(client)
    assert published.status_code == 201
    slot = published.json()["item"]
    assert slot["course_title"] == "Data Structures"

    available = client.get("/api/office-hours/slots", params={"course_code": "CS-201"}).json()["items"]
    assert [item["id"] for item in available] == [slot["id"]]
    assert client.get(
        "/api/office-hours/slots", params={"course_code": "Data Structures"}
    ).json()["items"][0]["id"] == slot["id"]
    booked = client.post(f"/api/office-hours/slots/{slot['id']}/book", json={"student_id": "demo-001"})
    assert booked.status_code == 201
    appointment = booked.json()["item"]
    assert appointment["appointment_status"] == "booked"
    assert appointment["student_id"] == "demo-001"

    student_view = client.get("/api/office-hours/appointments", params={"student_id": "demo-001"}).json()
    instructor_view = client.get("/api/office-hours/appointments", params={"instructor_id": "faculty-101"}).json()
    assert student_view["items"][0]["appointment_id"] == appointment["appointment_id"]
    assert instructor_view["items"][0]["course_code"] == "CS-201"
    assert client.get("/api/office-hours/slots", params={"course_code": "CS-201"}).json()["items"] == []

    cancelled = client.post(
        f"/api/office-hours/appointments/{appointment['appointment_id']}/cancel",
        json={"student_id": "demo-001"},
    )
    assert cancelled.json()["item"]["appointment_status"] == "cancelled"
    assert client.get("/api/office-hours/appointments", params={"student_id": "demo-001"}).json()["items"] == []
    assert client.get("/api/office-hours/slots", params={"course_code": "CS-201"}).json()["items"][0]["id"] == slot["id"]


def test_booked_slot_is_not_bookable_or_visible_as_available(client):
    slot = publish(client).json()["item"]
    assert client.post(f"/api/office-hours/slots/{slot['id']}/book", json={"student_id": "demo-001"}).status_code == 201
    assert client.post(f"/api/office-hours/slots/{slot['id']}/book", json={"student_id": "demo-002"}).status_code == 409
    assert client.get("/api/office-hours/slots").json()["items"] == []
    instructor_slots = client.get(
        "/api/office-hours/slots", params={"instructor_id": "faculty-101"}
    ).json()["items"]
    assert instructor_slots[0]["status"] == "booked"
    assert instructor_slots[0]["student_id"] == "demo-001"


def test_appointments_require_exactly_one_actor(client):
    assert client.get("/api/office-hours/appointments").status_code == 422
    assert client.get(
        "/api/office-hours/appointments", params={"student_id": "demo-001", "instructor_id": "faculty-101"}
    ).status_code == 422
