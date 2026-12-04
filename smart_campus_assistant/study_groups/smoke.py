"""Exercise study-session creation, joining, and search against a campus API."""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta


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
    token = uuid.uuid4().hex[:10]
    course = f"SMOKE-{token.upper()}"
    starts_at = (datetime.now(UTC) + timedelta(days=7)).replace(microsecond=0).isoformat()
    session = request_json(
        base_url,
        "/api/study-groups",
        method="POST",
        body={
            "student_id": "demo-001",
            "course": course,
            "starts_at": starts_at,
            "location": "Campus library",
            "capacity": 2,
            "note": "End-to-end smoke session",
        },
    )["item"]

    if session.get("participant_count") != 1 or session.get("capacity") != 2:
        raise RuntimeError("A new study session did not show its creator and capacity")

    joined = request_json(
        base_url,
        f"/api/study-groups/{session['id']}/members",
        method="POST",
        body={"student_id": "demo-002"},
    )["item"]
    if joined.get("participant_count") != 2 or joined.get("status") != "full":
        raise RuntimeError("Joining the study session did not fill its displayed capacity")

    query = urllib.parse.urlencode({"student_id": "demo-002", "query": course})
    results = request_json(base_url, f"/api/study-groups?{query}")["items"]
    found = next((item for item in results if item["id"] == session["id"]), None)
    if found is None:
        raise RuntimeError("The joined study session was missing from course search")
    if found.get("participant_count") != 2 or found.get("capacity") != 2:
        raise RuntimeError("Search did not display the full study-session capacity (2/2)")
    if found.get("status") != "full":
        raise RuntimeError("The searched study session was not marked full")

    print(f"Study-group smoke passed: session {session['id']} is searchable and full (2/2).")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Campus API root, for example http://localhost:8000")
    args = parser.parse_args(argv)
    try:
        run(args.base_url)
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        print(f"Study-group smoke failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
