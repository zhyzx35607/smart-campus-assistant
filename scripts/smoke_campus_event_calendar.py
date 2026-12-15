"""通过真实 HTTP 服务验证校园活动日期筛选和收藏持久化。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STUDENT_ID = "smoke-campus-events"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request_json(base_url: str, path: str, *, method="GET", params=None, body=None):
    url = f"{base_url}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    data = json.dumps(body).encode() if body is not None else None
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method=method,
    )
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def start_server(database: Path, port: int) -> subprocess.Popen:
    environment = os.environ.copy()
    environment["CAMPUS_DB_PATH"] = str(database)
    return subprocess.Popen(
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
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wait_for_server(process: subprocess.Popen, base_url: str) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"API 服务启动失败，进程退出码为 {process.returncode}。")
        try:
            status, _ = request_json(base_url, "/api/health")
            if status == 200:
                return
        except (OSError, URLError, TimeoutError):
            pass
        time.sleep(0.1)
    raise RuntimeError("API 服务在 15 秒内未就绪。")


def stop_server(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main() -> None:
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="campus-event-calendar-smoke-", dir=temporary_root) as temporary:
        database = Path(temporary) / "campus.sqlite3"
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        process = start_server(database, port)
        try:
            wait_for_server(process, base_url)
            status, response = request_json(
                base_url, "/api/campus-events", params={"student_id": STUDENT_ID}
            )
            require(status == 200, "查询校园活动失败。")
            events = response.get("items")
            require(isinstance(events, list) and events, "没有返回本地样例活动。")

            selected_date = events[0]["date"]
            selected_events = [event for event in events if event["date"] == selected_date]
            status, filtered = request_json(
                base_url,
                "/api/campus-events",
                params={
                    "student_id": STUDENT_ID,
                    "from_date": selected_date,
                    "to_date": selected_date,
                },
            )
            require(status == 200, "按日期范围筛选校园活动失败。")
            require(
                [event["id"] for event in filtered.get("items", [])]
                == [event["id"] for event in selected_events],
                f"{selected_date} 的筛选结果不正确。",
            )

            event_id = selected_events[0]["id"]
            status, favorite = request_json(
                base_url,
                f"/api/campus-events/{event_id}/favorite",
                method="POST",
                body={"student_id": STUDENT_ID},
            )
            require(status == 200 and favorite.get("item", {}).get("is_favorite") is True,
                    "收藏校园活动失败。")
        finally:
            stop_server(process)

        restarted_process = start_server(database, port)
        try:
            wait_for_server(restarted_process, base_url)
            status, persisted = request_json(
                base_url, "/api/campus-events", params={"student_id": STUDENT_ID}
            )
            require(status == 200, "服务重启后查询校园活动失败。")
            persisted_event = next(
                (event for event in persisted.get("items", []) if event["id"] == event_id),
                None,
            )
            require(persisted_event is not None and persisted_event["is_favorite"],
                    "服务重启后收藏状态未持久化。")

            status, unfavorite = request_json(
                base_url,
                f"/api/campus-events/{event_id}/favorite",
                method="DELETE",
                params={"student_id": STUDENT_ID},
            )
            require(status == 200 and unfavorite.get("item", {}).get("is_favorite") is False,
                    "取消收藏校园活动失败。")
        finally:
            stop_server(restarted_process)

    print("校园活动日期筛选、收藏、重启后持久化及取消收藏验证通过。")


if __name__ == "__main__":
    main()
