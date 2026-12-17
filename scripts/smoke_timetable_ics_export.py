"""Start the real API and verify timetable ICS export through chat."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STUDENT_ID = "smoke-timetable-ics"
TERM_START = "2026-09-07"
TERM_END = "2026-09-20"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象：{url}")
    return result


def post_calendar(url: str, payload: dict) -> tuple[str, str, str]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        return (
            response.read().decode("utf-8-sig"),
            response.headers.get_content_type(),
            response.headers.get("Content-Disposition", ""),
        )


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_path.read_text(encoding='utf-8')}")
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 服务超时：\n{log_path.read_text(encoding='utf-8')}")


def insert_test_data(database_path: Path) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (STUDENT_ID, "ICS 导出冒烟学期", TERM_START, TERM_END, "Asia/Shanghai"),
        )
        db.executemany(
            "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
            [
                ("smoke-ics-room-1", "星轨教学楼", "A101", 40),
                ("smoke-ics-room-2", "晨光教学楼", "B202", 40),
            ],
        )
        schedules = [
            (92001, STUDENT_ID, 1, "course", "第二周周一课程", "smoke-ics-room-1", "09:00", "10:30", None),
            (92002, STUDENT_ID, 3, "course", "第二周周三课程", "smoke-ics-room-2", "13:00", "14:00", None),
        ]
        db.executemany("INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", schedules)
        db.executemany(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) VALUES (?, ?, ?)",
            [(schedule_id, "1-2", None) for schedule_id, *_ in schedules],
        )


def check_download(base_url: str) -> None:
    ics, content_type, disposition = post_calendar(
        f"{base_url}/api/course-calendar/export",
        {
            "student_id": STUDENT_ID,
            "export_start": "2026-09-14",
            "export_end": "2026-09-20",
        },
    )
    if content_type != "text/calendar":
        raise RuntimeError(f"课表导出未返回 text/calendar：{content_type}")
    if ".ics" not in disposition.casefold():
        raise RuntimeError(f"ICS 下载缺少 .ics 文件名：{disposition!r}")
    check_ics(ics)


def check_ics(ics: str) -> None:
    if "BEGIN:VCALENDAR\r\n" not in ics or "END:VCALENDAR" not in ics:
        raise RuntimeError("下载内容不是有效的 iCalendar 文本。")
    for timezone_field in (
        "TZID:Asia/Shanghai\r\n",
        "X-WR-TIMEZONE:Asia/Shanghai\r\n",
        "X-LIC-LOCATION:Asia/Shanghai\r\n",
    ):
        if timezone_field not in ics:
            raise RuntimeError(f"ICS 缺少时区字段：{timezone_field.strip()}")

    events = [block for block in ics.split("BEGIN:VEVENT\r\n")[1:] if "END:VEVENT" in block]
    if len(events) != 2:
        raise RuntimeError(f"2026-09-14 所在周应导出 2 场课程，实际为 {len(events)} 场。")
    expected = {
        "第二周周一课程": (
            "DTSTART;TZID=Asia/Shanghai:20260914T090000\r\n",
            "DTEND;TZID=Asia/Shanghai:20260914T103000\r\n",
            "LOCATION:星轨教学楼 A101\r\n",
        ),
        "第二周周三课程": (
            "DTSTART;TZID=Asia/Shanghai:20260916T130000\r\n",
            "DTEND;TZID=Asia/Shanghai:20260916T140000\r\n",
            "LOCATION:晨光教学楼 B202\r\n",
        ),
    }
    for title, fields in expected.items():
        matching = [event for event in events if f"SUMMARY:{title}\r\n" in event]
        if len(matching) != 1 or any(field not in matching[0] for field in fields):
            raise RuntimeError(f"ICS 缺少预期周次、时段、地点或时区的事件：{title}")
    if any(
        date in ics
        for date in (
            "20260907T",
            "20260909T",
            "20260921T",
            "20260923T",
        )
    ):
        raise RuntimeError("ICS 包含所选周以外的课程事件。")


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
    with tempfile.TemporaryDirectory(prefix="timetable-ics-export-smoke-") as temporary:
        temp_dir = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        database_path = temp_dir / "campus.sqlite3"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "OPENAI_API_KEY": "",
        }
        process = None
        log_path = temp_dir / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log_file:
            try:
                process = subprocess.Popen(
                    [
                        sys.executable, "-m", "uvicorn", "server.main:app",
                        "--host", "127.0.0.1", "--port", str(port),
                    ],
                    cwd=ROOT,
                    env=environment,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                wait_for_api(process, base_url, log_path)
                insert_test_data(database_path)
                check_download(base_url)
            except Exception:
                if log_path.exists():
                    print(
                        f"FastAPI 日志：\n{log_path.read_text(encoding='utf-8', errors='replace')}",
                        file=sys.stderr,
                    )
                raise
            finally:
                stop_process(process)

    print("真实课表 ICS 冒烟通过：导出接口、所选周课程和 Asia/Shanghai 时区均符合预期。")


if __name__ == "__main__":
    main()
