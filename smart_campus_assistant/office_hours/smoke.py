"""Exercise instructor slot creation, student booking, and cancellation against a running API."""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta


def request_json(base_url, path, *, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot reach campus API at {base_url}: {exc.reason}") from exc


def run(base_url):
    token = uuid.uuid4().hex[:10].upper()
    instructor_id = f"prof-{token.lower()}"
    course_code = f"OH-{token}"
    course_title = "Office Hours Smoke Test"
    slot = request_json(
        base_url,
        "/api/office-hours/slots",
        method="POST",
        body={
            "instructor_id": instructor_id,
            "instructor_name": "Professor Demo",
            "course_code": course_code,
            "course_title": course_title,
            "date": (date.today() + timedelta(days=7)).isoformat(),
            "start": "11:00",
            "end": "11:30",
            "location": "Science Hall 204",
            "notes": "Bring questions about the course material.",
        },
    )["item"]
    slot_id = slot["id"]

    query = urllib.parse.urlencode({"course_code": course_code})
    available = request_json(base_url, f"/api/office-hours/slots?{query}")["items"]
    if not any(item["id"] == slot_id and item["course_title"] == course_title for item in available):
        raise RuntimeError("The published slot was missing from course availability")

    appointment = request_json(
        base_url,
        f"/api/office-hours/slots/{slot_id}/book",
        method="POST",
        body={"student_id": "demo-001"},
    )["item"]
    appointment_id = appointment["appointment_id"]
    if appointment.get("appointment_status") != "booked":
        raise RuntimeError("The appointment was not marked booked")

    student_query = urllib.parse.urlencode({"student_id": "demo-001"})
    upcoming = request_json(
        base_url, f"/api/office-hours/appointments?{student_query}"
    )["items"]
    listed = next((item for item in upcoming if item["appointment_id"] == appointment_id), None)
    if listed is None or listed.get("course_code") != course_code:
        raise RuntimeError("The booked appointment was missing from the student's upcoming list")
    instructor_query = urllib.parse.urlencode({"instructor_id": instructor_id})
    instructor_upcoming = request_json(
        base_url, f"/api/office-hours/appointments?{instructor_query}"
    )["items"]
    reviewed = next(
        (item for item in instructor_upcoming if item["appointment_id"] == appointment_id), None
    )
    if reviewed is None or reviewed.get("student_id") != "demo-001":
        raise RuntimeError("The booked appointment was missing from the instructor's upcoming list")

    cancelled = request_json(
        base_url,
        f"/api/office-hours/appointments/{appointment_id}/cancel",
        method="POST",
        body={"student_id": "demo-001"},
    )["item"]
    if cancelled.get("appointment_status") != "cancelled":
        raise RuntimeError("The appointment was not marked cancelled")
    remaining = request_json(
        base_url, f"/api/office-hours/appointments?{student_query}"
    )["items"]
    if any(item["appointment_id"] == appointment_id for item in remaining):
        raise RuntimeError("The cancelled appointment still appeared in the student's upcoming list")
    restored = request_json(base_url, f"/api/office-hours/slots?{query}")["items"]
    if not any(item["id"] == slot_id for item in restored):
        raise RuntimeError("Cancelling the appointment did not restore the available slot")

    print(
        f"Office-hours smoke passed: instructor {instructor_id} published slot {slot_id}; "
        f"demo-001 booked and cancelled appointment {appointment_id}."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", required=True, help="Campus API root, for example http://localhost:8000"
    )
    args = parser.parse_args(argv)
    try:
        run(args.base_url)
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        print(f"Office-hours smoke failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
