"""Run the available-room API against a temporary database and timetable."""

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
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    try:
        with urlopen(url, timeout=3) as response:
            if response.status != 200:
                raise RuntimeError(f"查询失败，HTTP {response.status}：{url}")
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"查询失败，HTTP {error.code}：{url}\n{error.read().decode()}") from error


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_path.read_text(encoding='utf-8')}")
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError, RuntimeError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 服务超时：\n{log_path.read_text(encoding='utf-8')}")


def create_fixture_data(db_path: Path) -> None:
    with sqlite3.connect(db_path) as db:
        db.executemany(
            """INSERT INTO classrooms
               (id, building, name, capacity, campus, room_type) VALUES (?, ?, ?, ?, ?, ?)""",
            (
                ("smoke-room-small", "Smoke Hall", "101", 12, "Smoke Campus", "Classroom"),
                ("smoke-room-medium", "Smoke Hall", "202", 40, "Smoke Campus", "Classroom"),
                ("smoke-room-large", "Smoke Hall", "303", 72, "Smoke Campus", "Classroom"),
            ),
        )
        db.execute(
            """INSERT INTO schedule
               (student_id, weekday, kind, title, classroom_id, start, end, date)
               VALUES (?, ?, ?, ?, ?, ?, ?, NULL)""",
            ("smoke-user", 3, "course", "Temporary timetable fixture", "smoke-room-small", "14:00", "15:00"),
        )


def query(base_url: str, parameters: dict) -> dict:
    return get_json(f"{base_url}/api/room-finder?{urlencode(parameters)}")


def check_queries(base_url: str) -> None:
    common = {
        "student_id": "smoke-user",
        "date": "2026-11-04",
        "start": "09:00",
        "end": "10:00",
        "campus": "Smoke Campus",
        "room_type": "Classroom",
    }

    available = query(base_url, common)
    available_items = available.get("items", [])
    available_ids = {room.get("id") for room in available_items}
    expected_ids = {"smoke-room-small", "smoke-room-medium", "smoke-room-large"}
    if available.get("conflicts") or available_ids != expected_ids:
        raise RuntimeError(f"基础可用教室查询结果不符合临时样例数据：{available}")

    capacity_filtered = query(base_url, {**common, "min_capacity": 40})
    capacity_items = capacity_filtered.get("items", [])
    capacity_ids = {room.get("id") for room in capacity_items}
    if capacity_ids != {"smoke-room-medium", "smoke-room-large"} or any(
        room.get("capacity", 0) < 40 for room in capacity_items
    ):
        raise RuntimeError(f"最低容量筛选未返回容量不小于 40 的教室：{capacity_filtered}")

    no_match = query(base_url, {**common, "min_capacity": 100})
    if no_match.get("items") != []:
        raise RuntimeError(f"最低容量超过所有教室时仍返回匹配项：{no_match}")


def main() -> None:
    with tempfile.TemporaryDirectory(
        prefix="smoke-available-room-search-", dir=os.environ.get("TMPDIR") or None
    ) as temporary:
        temp_dir = Path(temporary)
        db_path = temp_dir / "campus.sqlite3"
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(db_path)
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
                create_fixture_data(db_path)
                check_queries(base_url)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    print("真实 FastAPI HTTP 查询通过：可用教室、最低容量筛选和无匹配结果。")


if __name__ == "__main__":
    main()
