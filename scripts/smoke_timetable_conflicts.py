"""启动真实 FastAPI 服务并验证课表重叠冲突查询。"""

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
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
TERM_START = "2026-09-07"
TERM_END = "2026-09-18"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=3) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise RuntimeError(f"接口未返回 JSON 对象：{url}")
    return result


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
    overlap_student = "smoke-overlap"
    clear_student = "smoke-clear"
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            [
                (overlap_student, "冲突冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
                (clear_student, "无冲突冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
            ],
        )
        schedules = [
            (91001, overlap_student, 1, "course", "重叠课程甲", "orbit-101", "09:00", "10:00", None),
            (91002, overlap_student, 1, "course", "重叠课程乙", "orbit-204", "09:30", "10:30", None),
            (91003, overlap_student, 1, "course", "相邻课程", "light-201", "10:30", "11:30", None),
            (91004, clear_student, 1, "course", "无冲突课程", "orbit-101", "12:00", "13:00", None),
        ]
        db.executemany("INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", schedules)
        db.executemany(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) VALUES (?, ?, ?)",
            [(schedule_id, "1-2", None) for schedule_id, *_ in schedules],
        )


def check_conflicts(base_url: str) -> None:
    overlap_result = get_json(
        f"{base_url}/api/course-calendar/conflicts?"
        f"{urlencode({'student_id': 'smoke-overlap'})}"
    )
    conflicts = overlap_result.get("conflicts")
    if not isinstance(conflicts, list) or overlap_result.get("conflict_count") != len(conflicts):
        raise RuntimeError(f"冲突接口缺少一致的 conflict_count/conflicts：{overlap_result}")
    if len(conflicts) != 2:
        raise RuntimeError(f"两周课表应每周报告一组冲突，实际为 {len(conflicts)} 组：{conflicts}")

    expected_dates = {"2026-09-07", "2026-09-14"}
    actual_dates = set()
    for conflict in conflicts:
        actual_dates.add(conflict.get("date"))
        courses = conflict.get("courses", [])
        titles = {course.get("title") for course in courses}
        if titles != {"重叠课程甲", "重叠课程乙"}:
            raise RuntimeError(f"冲突对不符或相邻课程被误报：{conflict}")
        if (conflict.get("overlap_start"), conflict.get("overlap_end")) != ("09:30", "10:00"):
            raise RuntimeError(f"冲突时段不符：{conflict}")
        if not TERM_START <= conflict.get("date", "") <= TERM_END:
            raise RuntimeError(f"冲突日期超出测试学期：{conflict}")
    if actual_dates != expected_dates:
        raise RuntimeError(f"每周冲突日期不符：{actual_dates}")

    clear_result = get_json(
        f"{base_url}/api/course-calendar/conflicts?"
        f"{urlencode({'student_id': 'smoke-clear'})}"
    )
    if clear_result.get("conflict_count") != 0 or clear_result.get("conflicts") != []:
        raise RuntimeError(f"无冲突课表应明确返回 conflict_count=0/conflicts=[]：{clear_result}")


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
    with tempfile.TemporaryDirectory(
        prefix="timetable-conflicts-smoke-", dir=os.environ.get("TMPDIR") or None
    ) as temporary:
        temp_dir = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        database_path = temp_dir / "campus.sqlite3"
        environment = {**os.environ, "CAMPUS_DB_PATH": str(database_path)}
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
                check_conflicts(base_url)
            except Exception:
                if log_path.exists():
                    print(f"FastAPI 日志：\n{log_path.read_text(encoding='utf-8', errors='replace')}", file=sys.stderr)
                raise
            finally:
                stop_process(process)

    print("真实课表冲突 API 冒烟通过：重叠对、相邻课程和无冲突结果均符合预期。")


if __name__ == "__main__":
    main()
