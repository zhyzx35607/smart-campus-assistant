"""Verify chat-driven schedule ICS export through a real API process."""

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
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STUDENT_ID = "smoke-schedule-ics"
EMPTY_STUDENT_ID = "smoke-schedule-empty"
TERM_START = "2026-09-07"
TERM_END = "2026-09-13"
EXPORT_MESSAGE = "请把我的课表导出为日历文件"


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


def post_json(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象：{url}")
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
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            [
                (STUDENT_ID, "ICS 导出冒烟学期", TERM_START, TERM_END, "Asia/Shanghai"),
                (EMPTY_STUDENT_ID, "空课表冒烟学期", TERM_START, TERM_END, "Asia/Shanghai"),
            ],
        )
        db.execute(
            "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
            ("smoke-schedule-ics-room", "星轨教学楼", "A101", 40),
        )
        db.execute(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                93201,
                STUDENT_ID,
                1,
                "course",
                "真实课表导出课程",
                "smoke-schedule-ics-room",
                "09:00",
                "10:30",
                None,
            ),
        )
        db.execute(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) "
            "VALUES (?, ?, ?)",
            (93201, "1", None),
        )


def download_and_check_calendar(base_url: str) -> None:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": EXPORT_MESSAGE, "student_id": STUDENT_ID},
    )
    data = result.get("data")
    if not isinstance(data, dict):
        raise TypeError(f"课表导出聊天响应缺少 data 对象：{result}")
    download_url = data.get("download_url")
    if not isinstance(download_url, str) or not download_url.strip():
        raise RuntimeError(f"课表导出聊天响应缺少 data.download_url：{result}")

    target_url = urljoin(f"{base_url}/", download_url)
    with urlopen(target_url, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"ICS 下载失败，HTTP {response.status}：{target_url}")
        content_type = response.headers.get_content_type()
        disposition = response.headers.get("Content-Disposition", "")
        ics = response.read().decode("utf-8-sig")
    if content_type != "text/calendar":
        raise TypeError(f"课表下载未返回 text/calendar：{content_type}")
    if ".ics" not in disposition.casefold():
        raise RuntimeError(f"ICS 下载缺少 .ics 文件名：{disposition!r}")
    check_ics(ics)


def check_ics(ics: str) -> None:
    if "BEGIN:VCALENDAR" not in ics or "END:VCALENDAR" not in ics:
        raise RuntimeError("下载内容不是有效的 iCalendar 文本。")
    expected_fields = (
        "SUMMARY:真实课表导出课程\r\n",
        "DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n",
        "DTEND;TZID=Asia/Shanghai:20260907T103000\r\n",
        "LOCATION:星轨教学楼 A101\r\n",
    )
    for field in expected_fields:
        if field not in ics:
            raise RuntimeError(f"ICS 缺少真实课表字段：{field.strip()}")


def check_empty_schedule(base_url: str) -> None:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": EXPORT_MESSAGE, "student_id": EMPTY_STUDENT_ID},
    )
    answer = result.get("answer")
    if not isinstance(answer, str) or not any(
        phrase in answer for phrase in ("没有课程", "暂无可导出课程")
    ):
        raise RuntimeError(f"无课程学生未收到明确的空课表提示：{result}")
    data = result.get("data")
    if data is not None and not isinstance(data, dict):
        raise RuntimeError(f"无课程学生返回了意外的 data：{result}")
    if isinstance(data, dict) and data.get("download_url"):
        raise RuntimeError(f"无课程学生不应收到 download_url：{result}")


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
        prefix="schedule-ics-export-smoke-", dir=temporary_root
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
                download_and_check_calendar(base_url)
                check_empty_schedule(base_url)
            except Exception:
                if log_path.exists():
                    print(
                        f"FastAPI 日志：\n{log_path.read_text(encoding='utf-8', errors='replace')}",
                        file=sys.stderr,
                    )
                raise
            finally:
                stop_process(process)

    print("真实课表 ICS 导出冒烟通过：聊天下载、课程字段及无课程提示均符合预期。")


if __name__ == "__main__":
    main()
