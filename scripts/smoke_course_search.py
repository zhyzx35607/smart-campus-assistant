"""Verify course and instructor search through a real /api/chat endpoint."""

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
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STUDENT_ID = "smoke-course-search"
TOOL_NAME = "search_course_schedule"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def read_server_log(log_path: Path) -> str:
    if not log_path.exists():
        return ""
    return log_path.read_text(encoding="utf-8", errors="replace")


def get_json(url: str) -> dict:
    with urlopen(url, timeout=3) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}: {url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象: {url}")
    return result


def post_json(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 200:
                raise RuntimeError(f"请求失败，HTTP {response.status}: {url}")
            result = json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"请求失败，HTTP {error.code}: {url}\n{detail}") from error
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象: {url}")
    return result


def wait_for_api(process: subprocess.Popen, base_url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("FastAPI 服务提前退出。")
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError, RuntimeError):
            time.sleep(0.2)
    raise RuntimeError("等待 FastAPI 服务超时。")


def insert_test_data(database_path: Path) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(
            "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
            ("smoke-course-search-room", "明德楼", "A203", 40),
        )
        db.execute(
            """INSERT INTO schedule
               (id, student_id, weekday, kind, title, classroom_id, start, end, date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (99001, STUDENT_ID, 3, "course", "高等数学", "smoke-course-search-room", "13:00", "14:30", None),
        )
        db.execute(
            """INSERT INTO schedule_instructors (schedule_id, instructor_name)
               VALUES (?, ?)""",
            (99001, "林老师"),
        )


def chat(base_url: str, message: str) -> tuple[dict, str]:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": message, "student_id": STUDENT_ID},
    )
    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError(f"/api/chat 未返回非空 answer: {result}")
    return result, answer


def assert_course_result(result: dict, answer: str, query_type: str) -> None:
    if result.get("tool") != TOOL_NAME:
        raise RuntimeError(f"{query_type}查询应调用 {TOOL_NAME}: {result}")

    data = result.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or len(items) != 1:
        raise RuntimeError(f"{query_type}查询应返回一门课程: {result}")

    item = items[0]
    expected = {
        "title": "高等数学",
        "weekday": 3,
        "start": "13:00",
        "end": "14:30",
        "building": "明德楼",
        "classroom": "A203",
        "teacher_name": "林老师",
    }
    actual = {key: item.get(key) for key in expected}
    if actual != expected:
        raise RuntimeError(f"{query_type}查询课程详情不符: {actual}")

    for value in ("高等数学", "林老师", "星期三", "13:00", "14:30", "明德楼", "A203"):
        if value not in answer:
            raise RuntimeError(f"{query_type}查询回答未展示 {value!r}: {answer}")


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
        prefix="course-search-smoke-", dir=os.environ.get("TMPDIR") or None
    ) as temporary:
        temp_dir = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        database_path = temp_dir / "course-search.sqlite3"
        log_path = temp_dir / "uvicorn.log"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "OPENAI_API_KEY": "",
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
                    ],
                    cwd=ROOT,
                    env=environment,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                wait_for_api(process, base_url)
                insert_test_data(database_path)

                for query_type, message in (
                    ("课程", "查找课程高等数学的课表"),
                    ("教师", "查找教师林老师的课表"),
                ):
                    result, answer = chat(base_url, message)
                    assert_course_result(result, answer, query_type)

                result, answer = chat(base_url, "查找不存在的量子考古学课程")
                if result.get("tool") != TOOL_NAME:
                    raise RuntimeError(f"无匹配查询应调用 {TOOL_NAME}: {result}")
                data = result.get("data")
                if not isinstance(data, dict) or data.get("items") != []:
                    raise RuntimeError(f"无匹配查询应返回空 items 列表: {result}")
                if not any(phrase in answer for phrase in ("没有找到", "未找到", "没有匹配", "暂无符合")):
                    raise RuntimeError(f"无匹配查询未给出清晰提示: {answer}")
            except Exception:
                server_log = read_server_log(log_path)
                if server_log:
                    print(f"FastAPI 日志:\n{server_log}", file=sys.stderr)
                raise
            finally:
                stop_process(process)

    print("Course and instructor search smoke test passed.")


if __name__ == "__main__":
    main()
