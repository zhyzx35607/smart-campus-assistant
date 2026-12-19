"""Verify the selected-week course calendar export through a real API process."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

try:
    from icalendar import Calendar
except ImportError as error:
    raise SystemExit(
        "缺少 Python 依赖 icalendar；请先运行 "
        "`python -m pip install -r scripts/requirements-course-calendar-smoke.txt`。"
    ) from error

ROOT = Path(__file__).resolve().parents[1]
STUDENT_ID = "smoke-week-calendar"
EMPTY_WEEK_STUDENT_ID = "smoke-week-calendar-empty"
TERM_START = "2026-09-07"
TERM_END = "2026-09-20"
TIME_ZONE = "Asia/Shanghai"

EXPECTED_EVENTS = {
    1: {
        "每周课程": ("2026-09-07", "09:00", "10:30", "星轨教学楼 A101"),
        "单周课程": ("2026-09-08", "11:00", "12:00", "星轨教学楼 A102"),
    },
    2: {
        "每周课程": ("2026-09-14", "09:00", "10:30", "星轨教学楼 A101"),
        "双周课程": ("2026-09-16", "13:00", "14:00", "晨光教学楼 B202"),
        "指定周课程": ("2026-09-17", "15:00", "16:00", "晨光教学楼 B203"),
    },
}


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_path.read_text(encoding='utf-8')}")
        try:
            with urlopen(f"{base_url}/api/health", timeout=5) as response:
                if response.status == 200 and json.load(response).get("status") == "ok":
                    return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 服务超时：\n{log_path.read_text(encoding='utf-8')}")


def insert_course(
    db: sqlite3.Connection,
    course_id: int,
    student_id: str,
    title: str,
    weekday: int,
    start: str,
    end: str,
    building: str,
    room: str,
    teaching_weeks: str,
    week_parity: str | None,
) -> None:
    room_id = f"smoke-week-room-{course_id}"
    db.execute(
        "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
        (room_id, building, room, 40),
    )
    db.execute(
        "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_id, student_id, weekday, "course", title, room_id, start, end, None),
    )
    db.execute(
        "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) "
        "VALUES (?, ?, ?)",
        (course_id, teaching_weeks, week_parity),
    )


def insert_test_data(database_path: Path) -> None:
    with sqlite3.connect(database_path) as db:
        db.executemany(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            [
                (STUDENT_ID, "指定周导出冒烟学期", TERM_START, TERM_END, TIME_ZONE),
                (EMPTY_WEEK_STUDENT_ID, "空周导出冒烟学期", TERM_START, TERM_END, TIME_ZONE),
            ],
        )
        insert_course(
            db, 94101, STUDENT_ID, "每周课程", 1, "09:00", "10:30",
            "星轨教学楼", "A101", "weekly", None,
        )
        insert_course(
            db, 94102, STUDENT_ID, "单周课程", 2, "11:00", "12:00",
            "星轨教学楼", "A102", "odd", "odd",
        )
        insert_course(
            db, 94103, STUDENT_ID, "双周课程", 3, "13:00", "14:00",
            "晨光教学楼", "B202", "even", "even",
        )
        insert_course(
            db, 94104, STUDENT_ID, "指定周课程", 4, "15:00", "16:00",
            "晨光教学楼", "B203", "2", None,
        )
        insert_course(
            db, 94105, EMPTY_WEEK_STUDENT_ID, "仅单周课程", 2, "10:00", "11:00",
            "星轨教学楼", "A105", "odd", "odd",
        )


def database_snapshot(database_path: Path, student_id: str) -> tuple:
    with sqlite3.connect(database_path) as db:
        return (
            tuple(tuple(row) for row in db.execute(
                "SELECT * FROM course_calendar_terms WHERE student_id = ?", (student_id,)
            )),
            tuple(tuple(row) for row in db.execute(
                "SELECT * FROM schedule WHERE student_id = ? ORDER BY id", (student_id,)
            )),
            tuple(tuple(row) for row in db.execute(
                """SELECT p.* FROM course_week_patterns AS p
                   JOIN schedule AS s ON s.id = p.schedule_id
                   WHERE s.student_id = ? ORDER BY p.schedule_id""",
                (student_id,),
            )),
            tuple(tuple(row) for row in db.execute(
                "SELECT * FROM course_schedule_adjustments WHERE student_id = ? ORDER BY id",
                (student_id,),
            )),
        )


def check_week_export(base_url: str, week: int) -> None:
    query = urlencode({"student_id": STUDENT_ID, "week": week})
    with urlopen(f"{base_url}/api/course-calendar/export?{query}", timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"第 {week} 周 ICS 导出失败，HTTP {response.status}。")
        content_type = response.headers.get_content_type()
        disposition = response.headers.get("Content-Disposition", "")
        body = response.read()

    expected_filename = f"course-calendar-{TERM_START}-week-{week}.ics"
    if content_type != "text/calendar":
        raise TypeError(f"第 {week} 周导出未返回 text/calendar：{content_type}")
    if f'filename="{expected_filename}"' not in disposition:
        raise RuntimeError(f"第 {week} 周下载文件名不符：{disposition!r}")

    try:
        calendar = Calendar.from_ical(body)
    except Exception as error:
        raise RuntimeError(f"第 {week} 周下载内容不是可解析的 iCalendar。") from error
    if str(calendar.get("X-WR-TIMEZONE", "")) != TIME_ZONE:
        raise RuntimeError(f"第 {week} 周 ICS 时区不符：{calendar.get('X-WR-TIMEZONE')}")
    zones = [str(zone.get("TZID", "")) for zone in calendar.walk("VTIMEZONE")]
    if TIME_ZONE not in zones:
        raise RuntimeError(f"第 {week} 周 ICS 缺少 {TIME_ZONE} 时区定义。")

    actual_events = {}
    for event in calendar.walk("VEVENT"):
        title = str(event.get("SUMMARY", ""))
        if title in actual_events:
            raise RuntimeError(f"第 {week} 周 ICS 出现重复课程：{title}")
        start_property = event.get("DTSTART")
        end_property = event.get("DTEND")
        if start_property is None or end_property is None:
            raise RuntimeError(f"第 {week} 周课程缺少开始或结束时间：{title}")
        if (
            start_property.params.get("TZID") != TIME_ZONE
            or end_property.params.get("TZID") != TIME_ZONE
        ):
            raise RuntimeError(f"第 {week} 周课程未使用 {TIME_ZONE} 时区：{title}")

        start = start_property.dt
        end = end_property.dt
        if start.tzinfo is None or end.tzinfo is None:
            raise RuntimeError(f"第 {week} 周课程缺少明确时区：{title}")
        if start.utcoffset() != timedelta(hours=8) or end.utcoffset() != timedelta(hours=8):
            raise RuntimeError(f"第 {week} 周课程时区偏移不是 +08:00：{title}")
        actual_events[title] = (
            start.strftime("%Y-%m-%d"),
            start.strftime("%H:%M"),
            end.strftime("%H:%M"),
            str(event.get("LOCATION", "")),
        )

    if actual_events != EXPECTED_EVENTS[week]:
        raise RuntimeError(
            f"第 {week} 周 ICS 课程不符。\n"
            f"预期：{EXPECTED_EVENTS[week]}\n实际：{actual_events}"
        )


def check_empty_week(base_url: str) -> None:
    query = urlencode({"student_id": EMPTY_WEEK_STUDENT_ID, "week": 2})
    try:
        with urlopen(f"{base_url}/api/course-calendar/export?{query}", timeout=10) as response:
            raise RuntimeError(f"无课程周预期返回 HTTP 422，实际返回 HTTP {response.status}。")
    except HTTPError as error:
        if error.code != 422:
            raise RuntimeError(f"无课程周返回 HTTP {error.code}，预期为 422。") from error
        payload = json.loads(error.read())
    detail = payload.get("detail", "")
    if "所选日期范围内没有可导出的课程" not in detail:
        raise RuntimeError(f"无课程周未返回明确提示：{detail!r}")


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
        prefix="course-calendar-week-export-smoke-", dir=temporary_root
    ) as temporary:
        temp_dir = Path(temporary)
        database_path = temp_dir / "campus.sqlite3"
        log_path = temp_dir / "uvicorn.log"
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "OPENAI_API_KEY": "",
            "TMPDIR": str(temp_dir),
            "TMP": str(temp_dir),
        }
        process = None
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
                before = database_snapshot(database_path, STUDENT_ID)
                check_week_export(base_url, 1)
                check_week_export(base_url, 2)
                after = database_snapshot(database_path, STUDENT_ID)
                if before != after:
                    raise RuntimeError("按教学周导出修改了个人课表数据。")
                check_empty_week(base_url)
            except Exception:
                if log_path.exists():
                    print(
                        "FastAPI 日志：\n"
                        + log_path.read_text(encoding="utf-8", errors="replace"),
                        file=sys.stderr,
                    )
                raise
            finally:
                stop_process(process)

    print("个人课表指定周 ICS 导出冒烟通过：周次筛选、事件字段、时区、空周提示及数据只读均符合预期。")


if __name__ == "__main__":
    main()
