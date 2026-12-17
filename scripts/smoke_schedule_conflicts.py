"""Start the real API and verify personal timetable conflicts."""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
TERM_START = "2026-09-07"
TERM_END = "2026-09-18"
CONFLICT_STUDENT_ID = "schedule-conflict-smoke-overlap"
CLEAR_STUDENT_ID = "schedule-conflict-smoke-clear"
EMPTY_STUDENT_ID = "schedule-conflict-smoke-empty"


def available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError(f"request failed with HTTP {response.status}: {url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"API response is not a JSON object: {url}")
    return result


def post_json(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError(f"request failed with HTTP {response.status}: {url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"API response is not a JSON object: {url}")
    return result


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                "FastAPI exited before becoming ready:\n"
                f"{log_path.read_text(encoding='utf-8', errors='replace')}"
            )
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    raise RuntimeError(
        "timed out waiting for FastAPI:\n"
        f"{log_path.read_text(encoding='utf-8', errors='replace')}"
    )


def insert_test_data(database_path: Path) -> None:
    """Insert terms and courses into the temporary database used by the API."""

    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            [
                (
                    CONFLICT_STUDENT_ID,
                    "课表冲突冒烟学期",
                    TERM_START,
                    TERM_END,
                    "Asia/Shanghai",
                ),
                (
                    CLEAR_STUDENT_ID,
                    "无冲突课表冒烟学期",
                    TERM_START,
                    TERM_END,
                    "Asia/Shanghai",
                ),
                (
                    EMPTY_STUDENT_ID,
                    "空课表冒烟学期",
                    TERM_START,
                    TERM_END,
                    "Asia/Shanghai",
                ),
            ],
        )
        db.executemany(
            "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
            [
                ("schedule-conflict-smoke-room-a", "星轨教学楼", "A101", 40),
                ("schedule-conflict-smoke-room-b", "星图教学楼", "B202", 40),
                ("schedule-conflict-smoke-room-c", "星海教学楼", "C303", 40),
            ],
        )
        schedules = [
            (
                95101,
                CONFLICT_STUDENT_ID,
                1,
                "course",
                "重叠课程甲",
                "schedule-conflict-smoke-room-a",
                "09:00",
                "10:00",
                None,
            ),
            (
                95102,
                CONFLICT_STUDENT_ID,
                1,
                "course",
                "重叠课程乙",
                "schedule-conflict-smoke-room-b",
                "09:30",
                "10:30",
                None,
            ),
            (
                95103,
                CONFLICT_STUDENT_ID,
                1,
                "course",
                "相邻课程",
                "schedule-conflict-smoke-room-c",
                "10:30",
                "11:30",
                None,
            ),
            (
                95104,
                CLEAR_STUDENT_ID,
                1,
                "course",
                "无冲突课程",
                "schedule-conflict-smoke-room-a",
                "12:00",
                "13:00",
                None,
            ),
        ]
        db.executemany("INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", schedules)
        db.executemany(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) "
            "VALUES (?, ?, ?)",
            [(schedule[0], "1-2", None) for schedule in schedules],
        )


def calendar_url(base_url: str, student_id: str) -> str:
    return f"{base_url}/api/course-calendar?{urlencode({'student_id': student_id})}"


def conflicts_url(base_url: str, student_id: str) -> str:
    return f"{base_url}/api/course-calendar/conflicts?{urlencode({'student_id': student_id})}"


def check_calendar(base_url: str, student_id: str, expected_titles: set[str]) -> dict:
    calendar = get_json(calendar_url(base_url, student_id))
    semester = calendar.get("semester")
    if not isinstance(semester, dict):
        raise RuntimeError(f"calendar response is missing semester: {calendar}")
    if (
        semester.get("start"),
        semester.get("end"),
        semester.get("time_zone"),
    ) != (TERM_START, TERM_END, "Asia/Shanghai"):
        raise RuntimeError(f"calendar semester is incorrect: {semester}")

    courses = calendar.get("courses")
    if not isinstance(courses, list) or not all(isinstance(course, dict) for course in courses):
        raise RuntimeError(f"calendar courses is missing or malformed: {calendar}")
    actual_titles = {course.get("title") for course in courses}
    if actual_titles != expected_titles:
        raise RuntimeError(
            f"calendar courses are incorrect: expected {expected_titles}, got {actual_titles}"
        )
    if not isinstance(calendar.get("adjustments"), list):
        raise RuntimeError(f"calendar adjustments is missing or malformed: {calendar}")
    return calendar


def check_conflicts(base_url: str) -> None:
    calendar = check_calendar(
        base_url,
        CONFLICT_STUDENT_ID,
        {"重叠课程甲", "重叠课程乙", "相邻课程"},
    )
    if len(calendar["courses"]) != 3:
        raise RuntimeError(f"overlap student should have three courses: {calendar}")

    result = get_json(conflicts_url(base_url, CONFLICT_STUDENT_ID))
    conflicts = result.get("conflicts")
    if not isinstance(conflicts, list) or result.get("conflict_count") != len(conflicts):
        raise RuntimeError(f"conflict_count and conflicts disagree: {result}")
    if len(conflicts) != 2:
        raise RuntimeError(f"two weekly occurrences should conflict twice: {result}")

    expected_dates = {"2026-09-07", "2026-09-14"}
    actual_dates = set()
    for conflict in conflicts:
        if not isinstance(conflict, dict):
            raise RuntimeError(f"conflict is not an object: {conflict}")
        actual_dates.add(conflict.get("date"))
        if conflict.get("weekday") != 1:
            raise RuntimeError(f"conflict weekday is incorrect: {conflict}")
        if (conflict.get("overlap_start"), conflict.get("overlap_end")) != (
            "09:30",
            "10:00",
        ):
            raise RuntimeError(f"conflict interval is incorrect: {conflict}")
        courses = conflict.get("courses")
        if not isinstance(courses, list) or len(courses) != 2:
            raise RuntimeError(f"conflict should contain both overlapping courses: {conflict}")
        titles = {course.get("title") for course in courses}
        if titles != {"重叠课程甲", "重叠课程乙"}:
            raise RuntimeError(f"conflict includes the wrong courses: {conflict}")
        if any(course.get("title") == "相邻课程" for course in courses):
            raise RuntimeError(f"adjacent course was reported as a conflict: {conflict}")
        locations = {course.get("location") for course in courses}
        if locations != {"星轨教学楼 A101", "星图教学楼 B202"}:
            raise RuntimeError(f"conflict locations are incorrect: {conflict}")
    if actual_dates != expected_dates:
        raise RuntimeError(f"weekly conflict dates are incorrect: {actual_dates}")


def check_clear_schedule(base_url: str) -> None:
    calendar = check_calendar(base_url, CLEAR_STUDENT_ID, {"无冲突课程"})
    if len(calendar["courses"]) != 1:
        raise RuntimeError(f"clear student should have one course: {calendar}")
    result = get_json(conflicts_url(base_url, CLEAR_STUDENT_ID))
    if result.get("conflict_count") != 0 or result.get("conflicts") != []:
        raise RuntimeError(f"clear timetable should have no conflicts: {result}")


def check_empty_schedule(base_url: str) -> None:
    calendar = check_calendar(base_url, EMPTY_STUDENT_ID, set())
    if calendar.get("courses") != [] or calendar.get("adjustments") != []:
        raise RuntimeError(f"empty timetable should return empty courses and adjustments: {calendar}")
    result = get_json(conflicts_url(base_url, EMPTY_STUDENT_ID))
    if result.get("conflict_count") != 0 or result.get("conflicts") != []:
        raise RuntimeError(f"empty timetable should have no conflicts: {result}")


def chat(base_url: str, student_id: str, message: str) -> tuple[dict, str]:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": message, "student_id": student_id},
    )
    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError(f"/api/chat returned an empty answer: {result}")
    if not re.search(r"[\u4e00-\u9fff]", answer):
        raise RuntimeError(f"/api/chat answer should contain Chinese text: {answer!r}")
    return result, answer


def chat_items(result: dict, context: str) -> list[dict]:
    data = result.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise RuntimeError(f"{context} /api/chat data.items is malformed: {result}")
    return items


def check_chat_conflicts(base_url: str) -> None:
    result, answer = chat(
        base_url,
        CONFLICT_STUDENT_ID,
        "请检查我的课表有没有时间冲突。",
    )
    items = chat_items(result, "overlap timetable")
    if {item.get("title") for item in items} != {"重叠课程甲", "重叠课程乙", "相邻课程"}:
        raise RuntimeError(f"/api/chat overlap timetable returned wrong courses: {result}")
    for expected in (
        "重叠课程甲",
        "重叠课程乙",
        "2026-09-07",
        "2026-09-14",
        "09:30",
        "10:00",
    ):
        if expected not in answer:
            raise RuntimeError(f"/api/chat conflict answer omitted {expected!r}: {answer}")
    if not any(term in answer for term in ("冲突", "时间重叠", "重叠时段")):
        raise RuntimeError(f"/api/chat conflict answer did not explain the overlap: {answer}")
    conflict_marker = "发现"
    conflict_section = answer[answer.find(conflict_marker) :] if conflict_marker in answer else ""
    if "相邻课程" in conflict_section:
        raise RuntimeError(f"/api/chat incorrectly reported the adjacent course as a conflict: {answer}")


def check_chat_clear_and_empty(base_url: str) -> None:
    clear_result, clear_answer = chat(
        base_url,
        CLEAR_STUDENT_ID,
        "请检查我的课表有没有时间冲突。",
    )
    clear_items = chat_items(clear_result, "clear timetable")
    if {item.get("title") for item in clear_items} != {"无冲突课程"}:
        raise RuntimeError(f"/api/chat clear timetable returned wrong courses: {clear_result}")
    if not any(
        phrase in clear_answer
        for phrase in ("无冲突", "没有冲突", "未发现冲突", "暂无冲突", "不存在时间冲突")
    ):
        raise RuntimeError(f"/api/chat clear timetable should report no conflicts: {clear_answer}")

    empty_result, empty_answer = chat(
        base_url,
        EMPTY_STUDENT_ID,
        "请查询我的本周课表。",
    )
    if chat_items(empty_result, "empty timetable"):
        raise RuntimeError(f"/api/chat empty timetable returned courses: {empty_result}")
    if not any(
        phrase in empty_answer
        for phrase in (
            "暂无课程",
            "没有课程",
            "无课程",
            "没有课表安排",
            "未找到课程",
            "没有课",
            "未查询到符合条件的课程或考试安排",
        )
    ):
        raise RuntimeError(f"/api/chat empty timetable should report no courses: {empty_answer}")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None:
        return
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> None:
    temporary_root = Path(
        os.environ.get("TMPDIR") or os.environ.get("TMP") or tempfile.gettempdir()
    )
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="schedule-conflicts-smoke-", dir=temporary_root
    ) as temporary:
        temp_dir = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        database_path = temp_dir / "campus.sqlite3"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "OPENAI_API_KEY": "",
            "TMPDIR": str(temp_dir),
            "TMP": str(temp_dir),
        }
        process = None
        log_path = temp_dir / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log_file:
            try:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "server.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--log-level",
                        "error",
                    ],
                    cwd=ROOT,
                    env=environment,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                wait_for_api(process, base_url, log_path)
                insert_test_data(database_path)
                check_conflicts(base_url)
                check_clear_schedule(base_url)
                check_empty_schedule(base_url)
                check_chat_conflicts(base_url)
                check_chat_clear_and_empty(base_url)
            except Exception:
                if log_path.exists():
                    print(
                        "FastAPI log:\n"
                        f"{log_path.read_text(encoding='utf-8', errors='replace')}",
                        file=sys.stderr,
                    )
                raise
            finally:
                stop_process(process)

    print(
        "Schedule conflict smoke test passed: calendar data, overlapping courses, "
        "adjacent courses, clear schedules, and empty schedules all matched expectations."
    )


if __name__ == "__main__":
    main()
