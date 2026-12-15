"""启动真实 FastAPI 服务并验证空闲教室查询的端到端行为。"""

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
sys.path.insert(0, str(ROOT))

from server.store import Store

STUDENT_ID = "smoke-campus-01"
MISSING_TIMETABLE_ID = "smoke-no-timetable"
QUERY_DATE = "2027-02-01"
CAMPUS = "云杉示范校区"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError(f"查询失败，HTTP {response.status}：{url}")
        return json.load(response)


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


def seed_fictional_timetable(database_path: Path) -> None:
    Store(database_path).initialize()
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany(
            """INSERT INTO classrooms (id, building, name, capacity, campus, room_type)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                ("smoke-cloud-101", "云杉教学楼", "101", 36, CAMPUS, "普通教室"),
                ("smoke-cloud-202", "云杉教学楼", "202", 52, CAMPUS, "普通教室"),
            ],
        )
        db.execute(
            """INSERT INTO course_calendar_terms
               (student_id, semester_name, start_date, end_date, time_zone)
               VALUES (?, ?, ?, ?, ?)""",
            (STUDENT_ID, "2027 春季示范学期", "2027-01-04", "2027-03-31", "Asia/Shanghai"),
        )
        db.execute(
            """INSERT INTO schedule
               (id, student_id, weekday, kind, title, classroom_id, start, end, date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (9801, STUDENT_ID, 1, "course", "云杉数据表达", "smoke-cloud-101", "14:00", "15:00", None),
        )
        db.execute(
            """INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity)
               VALUES (?, ?, ?)""",
            (9801, "", None),
        )


def query_url(base_url: str, student_id: str, start: str, end: str, **filters: str) -> str:
    parameters = {
        "student_id": student_id,
        "date": QUERY_DATE,
        "start": start,
        "end": end,
        **filters,
    }
    return f"{base_url}/api/room-finder?{urlencode(parameters)}"


def check_queries(base_url: str) -> None:
    common_filters = {"campus": CAMPUS, "room_type": "普通教室"}

    available = get_json(query_url(base_url, STUDENT_ID, "09:00", "10:00", **common_filters))
    if available.get("timetable_available") is not True:
        raise RuntimeError("已有示范课表的查询未报告 timetable_available: true。")
    if available.get("conflicts"):
        raise RuntimeError(f"无课时段错误地报告课程冲突：{available['conflicts']}")
    rooms = available.get("items", [])
    room = next((item for item in rooms if item.get("id") == "smoke-cloud-101"), None)
    if room is None:
        raise RuntimeError(f"空闲教室结果缺少云杉教学楼 101：{rooms}")
    if (
        room.get("location") != "云杉教学楼 101"
        or room.get("campus") != CAMPUS
        or room.get("room_type") != "普通教室"
        or room.get("capacity") != 36
        or room.get("available_from") != "09:00"
        or room.get("available_until") != "10:00"
    ):
        raise RuntimeError(f"空闲教室缺少正确地点、容量或时段：{room}")
    print(f"有匹配：{QUERY_DATE} 09:00–10:00，{CAMPUS} · 云杉教学楼 101，容量 36 人。")

    conflict = get_json(query_url(base_url, STUDENT_ID, "14:15", "14:45", **common_filters))
    if conflict.get("timetable_available") is not True:
        raise RuntimeError("课程冲突查询未识别到已有课表。")
    if conflict.get("items") != []:
        raise RuntimeError(f"与课程冲突的时段仍返回空闲教室：{conflict.get('items')}")
    if not any(
        item.get("title") == "云杉数据表达"
        and item.get("date") == QUERY_DATE
        and item.get("start") == "14:00"
        and item.get("end") == "15:00"
        and item.get("location") == "云杉教学楼 101"
        for item in conflict.get("conflicts", [])
    ):
        raise RuntimeError(f"课程冲突结果未说明课程、日期、时间和地点：{conflict.get('conflicts')}")
    print(f"课程冲突：{QUERY_DATE} 14:15–14:45 与云杉数据表达冲突，不返回教室。")

    missing = get_json(
        query_url(base_url, MISSING_TIMETABLE_ID, "09:00", "10:00", **common_filters)
    )
    if missing.get("timetable_available") is not False:
        raise RuntimeError("缺少课表的学生未报告 timetable_available: false。")
    if missing.get("items") != [] or missing.get("conflicts") != []:
        raise RuntimeError(f"缺少课表时错误地返回教室或课程冲突：{missing}")
    print("无课表数据：课表不可用，教室与冲突列表均为空，不能当作无匹配结果。")

    no_matches = get_json(
        query_url(
            base_url,
            STUDENT_ID,
            "09:00",
            "10:00",
            campus="不存在的示范校区",
            room_type="普通教室",
        )
    )
    if no_matches.get("items") != []:
        raise RuntimeError(f"无匹配筛选条件仍返回教室：{no_matches.get('items')}")
    if no_matches.get("timetable_available") is not True or no_matches.get("conflicts") != []:
        raise RuntimeError(f"无匹配筛选被误报为缺少课表或课程冲突：{no_matches}")
    print("无匹配结果：课表可用且无课程冲突，不存在的示范校区没有符合条件的教室。")


def stop_server(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="smoke-available-classrooms-") as temporary:
        temp_dir = Path(temporary)
        database_path = temp_dir / "campus.sqlite3"
        seed_fictional_timetable(database_path)

        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(database_path)
        log_path = temp_dir / "uvicorn.log"
        with log_path.open("w+", encoding="utf-8") as log_file:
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
                ],
                cwd=ROOT,
                env=environment,
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_for_api(process, base_url, log_path)
                print("真实查询入口：GET /api/room-finder，使用独立临时数据库与虚构课表。")
                check_queries(base_url)
            finally:
                stop_server(process)

    print("空闲教室烟测通过：地点/容量/时段、课程冲突、缺失课表和无匹配筛选均符合预期。")


if __name__ == "__main__":
    main()
