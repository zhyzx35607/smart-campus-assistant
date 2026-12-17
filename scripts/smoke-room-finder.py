"""启动真实 FastAPI 服务并验证示例课表下的空闲教室查询。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=3) as response:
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


def check_queries(base_url: str) -> None:
    common = {
        "student_id": "demo-001",
        "date": "2026-11-04",
    }
    conflict_query = urlencode({**common, "start": "14:00", "end": "15:00"})
    conflict = get_json(f"{base_url}/api/room-finder?{conflict_query}")
    if conflict.get("items") != []:
        raise RuntimeError("14:00–15:00 与“星图设计”冲突时仍返回可用教室。")
    if not any(
        item.get("title") == "星图设计"
        and item.get("start") == "14:00"
        and item.get("end") == "15:30"
        for item in conflict.get("conflicts", [])
    ):
        raise RuntimeError("冲突结果未指出“星图设计”课程。")

    free_query = urlencode(
        {
            **common,
            "start": "09:00",
            "end": "10:00",
            "campus": "星轨校区",
            "room_type": "普通教室",
        }
    )
    free = get_json(f"{base_url}/api/room-finder?{free_query}")
    items = free.get("items", [])
    if free.get("conflicts"):
        raise RuntimeError("09:00–10:00 空闲查询错误地报告了本人课程冲突。")
    if not items:
        raise RuntimeError("筛选星轨校区普通教室后没有返回示例教室。")
    for room in items:
        if (
            room.get("campus") != "星轨校区"
            or room.get("room_type") != "普通教室"
            or not room.get("location")
            or room.get("available_from") != "09:00"
            or room.get("available_until") != "10:00"
        ):
            raise RuntimeError(f"查询结果缺少地点、筛选值或空闲时段：{room}")


def main() -> None:
    with tempfile.TemporaryDirectory(
        prefix="smoke-room-finder-", dir=os.environ.get("TMPDIR") or None
    ) as temporary:
        temp_dir = Path(temporary)
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(temp_dir / "campus.sqlite3")
        with (temp_dir / "uvicorn.log").open("w+", encoding="utf-8") as log_file:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=environment,
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_for_api(process, base_url, temp_dir / "uvicorn.log")
                check_queries(base_url)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    print("真实 FastAPI 进程已加载示例数据：本人课程冲突排除、校区和教室类型筛选、地点及时段展示均通过。")


if __name__ == "__main__":
    main()
