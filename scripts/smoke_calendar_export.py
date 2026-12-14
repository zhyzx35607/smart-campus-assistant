#!/usr/bin/env python3
"""Verify the unified calendar download through the running campus API."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from icalendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
EXPORT_PATH = "/api/calendar/export"
STUDENT_ID = "demo-001"
CAMPUS_ZONE = ZoneInfo("Asia/Shanghai")
EXPORT_START = date(2026, 10, 5)
EXPORT_END = date(2026, 11, 2)
TIMED_TITLE = "数据报告, 初稿"
TIMED_DEADLINE = datetime(2026, 10, 4, 16, 15, tzinfo=UTC)
ALL_DAY_TITLE = "指定日期阅读"
MISSING_TITLE = "待安排草稿"
MISSING_ID = "local-undated"

COURSE_DATES = {
    "数据素养": ("2026-10-06", "2026-10-12", "2026-10-19", "2026-10-26"),
    "星图设计": ("2026-10-07", "2026-10-21"),
    "协作写作": ("2026-10-16", "2026-10-30"),
    "数字叙事": ("2026-10-13", "2026-10-27"),
}


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for_api(client: httpx.Client, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Campus API exited with status {process.returncode} during startup.")
        try:
            if client.get("/api/health", timeout=1).status_code == 200:
                return
        except httpx.RequestError:
            pass
        time.sleep(0.1)
    raise RuntimeError("Timed out waiting for the campus API.")


def verify_exports(client: httpx.Client) -> None:
    for title, due_at in (
        (TIMED_TITLE, TIMED_DEADLINE.isoformat()),
        ("范围后作业", "2026-11-02T16:00:00Z"),
    ):
        response = client.post("/api/coursework", json={
            "student_id": STUDENT_ID, "title": title, "course": "数据素养", "due_at": due_at,
        })
        assert response.status_code == 201, response.text

    request = {
        "student_id": STUDENT_ID,
        "export_start": EXPORT_START.isoformat(),
        "export_end": EXPORT_END.isoformat(),
        "coursework": [
            {"id": "local-date", "title": ALL_DAY_TITLE, "course": "数据素养", "deadline": EXPORT_END.isoformat()},
            {"id": MISSING_ID, "title": MISSING_TITLE, "course": "数据素养"},
        ],
    }
    course_events = {(title, day) for title, days in COURSE_DATES.items() for day in days}
    timed_event = (f"作业截止：{TIMED_TITLE}", EXPORT_START.isoformat())
    all_day_event = (f"作业截止：{ALL_DAY_TITLE}", EXPORT_END.isoformat())
    coursework_events = {timed_event, all_day_event}
    combined_uids = {}

    for kind, reminder, courses, coursework in (
        ("all", 10, course_events, coursework_events),
        ("courses", 30, course_events, set()),
        ("coursework", 0, set(), coursework_events),
    ):
        selection = {**request, "kind": kind, "reminder_minutes": reminder}
        response = client.post(EXPORT_PATH, json={**selection, "format": "preview"})
        assert response.status_code == 200, response.text
        preview = response.json()
        counts = {
            "total": len(courses) + len(coursework),
            "course_count": len(courses),
            "coursework_count": len(coursework),
            "all_day_count": int(bool(coursework)),
            "skipped_count": int(bool(coursework)),
        }
        expected = {**counts, "time_zone": CAMPUS_ZONE.key,
                    "export_start": request["export_start"], "export_end": request["export_end"]}
        assert {key: preview[key] for key in expected} == expected, (kind, preview)
        if coursework:
            [skipped] = preview["skipped"]
            assert (skipped["kind"], skipped["id"], skipped["title"]) == ("coursework", MISSING_ID, MISSING_TITLE), skipped
            assert "截止" in skipped["reason"], skipped
        else:
            assert preview["skipped"] == [], preview

        response = client.post(EXPORT_PATH, json=selection)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].partition(";")[0] == "text/calendar", response.headers
        assert response.headers["content-disposition"] == 'attachment; filename="campus-calendar.ics"', response.headers
        for header, key in (
            ("X-Calendar-Event-Count", "total"),
            ("X-Calendar-All-Day-Count", "all_day_count"),
            ("X-Calendar-Skipped-Count", "skipped_count"),
        ):
            assert response.headers[header] == str(preview[key]), (kind, response.headers)

        calendar = Calendar.from_ical(response.content)
        assert str(calendar["X-WR-TIMEZONE"]) == CAMPUS_ZONE.key, kind
        assert [str(zone["TZID"]) for zone in calendar.walk("VTIMEZONE")] == [CAMPUS_ZONE.key], kind
        events = {}
        for event in calendar.walk("VEVENT"):
            start = event.decoded("DTSTART")
            day = start.astimezone(CAMPUS_ZONE).date() if isinstance(start, datetime) else start
            key = (str(event["SUMMARY"]), day.isoformat())
            assert key not in events, (kind, key)
            events[key] = event
            alarms = event.walk("VALARM")
            if reminder and isinstance(start, datetime):
                [alarm] = alarms
                assert str(alarm["ACTION"]) == "DISPLAY", (kind, key)
                assert alarm.decoded("TRIGGER") == timedelta(minutes=-reminder), (kind, key)
            else:
                assert alarms == [], (kind, key)

        assert events.keys() == courses | coursework, (kind, sorted(events))
        uids = {key: str(event["UID"]) for key, event in events.items()}
        assert all(uids.values()) and len(set(uids.values())) == len(events), (kind, uids)
        if kind == "all":
            combined_uids = uids
        else:
            assert uids == {key: combined_uids[key] for key in events}, (kind, uids)

        if courses:
            for key in courses:
                for name in ("DTSTART", "DTEND"):
                    assert events[key][name].params.get("TZID") == CAMPUS_ZONE.key, (kind, key, name)
                    assert events[key].decoded(name).utcoffset() == timedelta(hours=8), (kind, key, name)
            moved = events["数据素养", "2026-10-06"]
            assert moved.decoded("DTSTART").strftime("%H:%M") == "09:00", kind
            assert moved.decoded("DTEND").strftime("%H:%M") == "10:30", kind
            assert str(moved["LOCATION"]) == "星轨教学楼 101", kind
        if coursework:
            timed = events[timed_event]
            assert timed.decoded("DTSTART") == TIMED_DEADLINE, kind
            assert timed["DTSTART"].to_ical().endswith(b"Z"), kind
            all_day = events[all_day_event]
            assert all_day.decoded("DTSTART") == EXPORT_END, kind
            assert all_day.decoded("DTEND") == EXPORT_END + timedelta(days=1), kind
            assert "具体时间" in str(all_day["DESCRIPTION"]), kind

        print(f"{kind}: {counts['total']} events, {counts['all_day_count']} all-day, {counts['skipped_count']} skipped")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="campus-calendar-smoke-") as directory:
        temporary = Path(directory)
        log_path = temporary / "uvicorn.log"
        port = free_port()
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                [
                    sys.executable, "-B", "-m", "uvicorn", "server.main:app",
                    "--host", "127.0.0.1", "--port", str(port), "--workers", "1",
                ],
                cwd=ROOT,
                env={**os.environ, "CAMPUS_DB_PATH": str(temporary / "campus.sqlite3")},
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False) as client:
                wait_for_api(client, process)
                verify_exports(client)
        except Exception:
            print(log_path.read_text(encoding="utf-8", errors="replace"), file=sys.stderr, end="")
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
