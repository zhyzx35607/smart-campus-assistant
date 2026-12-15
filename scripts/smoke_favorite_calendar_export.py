"""Exercise the campus-event favorite calendar download through a real server."""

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
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from icalendar import Calendar


ROOT = Path(__file__).resolve().parents[1]
EXPORT_PATH = "/api/campus-events/favorites/export"
STUDENT_ID = "smoke-favorite-calendar"
OTHER_STUDENT_ID = "smoke-other-calendar"
OVERNIGHT_TITLE = "中文跨夜星空摄影会"
UNDETERMINED_TITLE = "中文时间待定志愿服务"
OTHER_TITLE = "第二位同学的机器人工作坊"
TIME_ZONE = "Asia/Shanghai"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def encoded_params(params):
    # doseq keeps repeated event_ids query parameters intact.
    return urlencode(params, doseq=True)


def request_json(base_url: str, path: str, *, method="GET", params=None, body=None):
    url = f"{base_url}{path}"
    if params:
        url = f"{url}?{encoded_params(params)}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method=method,
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        try:
            payload = json.load(error)
        except (ValueError, TypeError):
            payload = {"detail": error.read().decode("utf-8", "replace")}
        return error.code, payload


def download_calendar(base_url: str, student_id: str, destination: Path, *, event_ids=None):
    params = [("student_id", student_id), ("time_zone", TIME_ZONE)]
    if event_ids is not None:
        params.extend(("event_ids", event_id) for event_id in event_ids)
    url = f"{base_url}{EXPORT_PATH}?{encoded_params(params)}"
    try:
        with urlopen(Request(url), timeout=5) as response:
            status, headers, content = response.status, response.headers, response.read()
    except HTTPError as error:
        return error.code, error.headers, error.read()
    destination.write_bytes(content)
    require(status == 200, f"下载收藏日历失败，HTTP {status}：{content[:300]!r}")
    require(headers.get_content_type() == "text/calendar", f"响应类型不是 text/calendar：{headers.get('Content-Type')}")
    require(
        re.search(r'filename="[^\"]+\.ics"', headers.get("Content-Disposition", ""), re.IGNORECASE),
        "日历下载响应未提供 ICS 文件名。",
    )
    try:
        calendar = Calendar.from_ical(content)
    except (ValueError, TypeError) as error:
        raise RuntimeError(f"下载内容无法解析为 iCalendar：{error}") from error
    return status, headers, calendar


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


def create_sample_events(database: Path) -> dict[str, int]:
    event_date = date.today() + timedelta(days=14)
    events = (
        (
            OVERNIGHT_TITLE,
            "使用校园天文台设备拍摄星空，活动持续到次日凌晨。",
            event_date.isoformat(),
            "23:30",
            "01:00",
            "星轨天文台",
            "通过天文社报名：https://campus.example/astronomy/register",
        ),
        (
            UNDETERMINED_TITLE,
            "欢迎参加校园志愿服务，具体安排另行通知。",
            (event_date + timedelta(days=1)).isoformat(),
            "",
            "",
            "晨光志愿服务中心",
            None,
        ),
        (
            OTHER_TITLE,
            "组装并体验校园服务机器人。",
            (event_date + timedelta(days=2)).isoformat(),
            "14:00",
            "15:30",
            "创新工坊 2F",
            "报名：https://campus.example/robotics",
        ),
    )
    with sqlite3.connect(database) as db:
        db.executemany(
            """INSERT INTO campus_events
               (title, description, date, start_time, end_time, location, registration_info)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            events,
        )
        rows = db.execute(
            "SELECT id, title FROM campus_events WHERE title IN (?, ?, ?)",
            (OVERNIGHT_TITLE, UNDETERMINED_TITLE, OTHER_TITLE),
        ).fetchall()
    event_ids = {title: event_id for event_id, title in rows}
    require(set(event_ids) == {OVERNIGHT_TITLE, UNDETERMINED_TITLE, OTHER_TITLE}, "写入样例活动失败。")
    return event_ids


def events_by_title(calendar: Calendar) -> dict[str, list]:
    result: dict[str, list] = {}
    for event in calendar.walk("VEVENT"):
        result.setdefault(decoded_text(event, "SUMMARY"), []).append(event)
    return result


def decoded_text(event, field: str) -> str:
    value = event.decoded(field)
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return str(value)


def expect_overnight_and_undetermined(calendar: Calendar, raw_ics: str, expected_count: str) -> str:
    events = events_by_title(calendar)
    require(set(events) == {OVERNIGHT_TITLE, UNDETERMINED_TITLE}, f"首位用户日历活动不正确：{sorted(events)}")
    require(expected_count == "2", f"X-Exported-Count 应为 2，实际为 {expected_count!r}。")

    overnight = events[OVERNIGHT_TITLE][0]
    start, end = overnight.decoded("DTSTART"), overnight.decoded("DTEND")
    require(isinstance(start, datetime) and isinstance(end, datetime), "跨夜活动 DTSTART/DTEND 应为日期时间。")
    require(start.strftime("%Y-%m-%d %H:%M") == f"{start.date()} 23:30", "跨夜活动开始时间不正确。")
    require(end.date() == start.date() + timedelta(days=1) and end.strftime("%H:%M") == "01:00",
            "跨夜活动结束时间应为次日 01:00。")
    require(decoded_text(overnight, "LOCATION") == "星轨天文台", "跨夜活动地点不正确。")
    require("https://campus.example/astronomy/register" in decoded_text(overnight, "URL"), "活动 URL 不正确。")
    require("TZID=Asia/Shanghai" in raw_ics and "X-WR-TIMEZONE:Asia/Shanghai" in raw_ics,
            "ICS 未声明请求的 Asia/Shanghai 时区。")

    undetermined = events[UNDETERMINED_TITLE][0]
    require(undetermined.get("DTSTART").params.get("VALUE") == "DATE", "时间未定活动应导出为全天日期。")
    require(undetermined.get("DTEND").params.get("VALUE") == "DATE", "时间未定活动应导出为全天日期。")
    require(decoded_text(undetermined, "LOCATION") == "晨光志愿服务中心", "时间未定活动地点不正确。")
    return decoded_text(overnight, "UID")


def expect_other_student(calendar: Calendar, expected_count: str) -> None:
    events = events_by_title(calendar)
    require(set(events) == {OTHER_TITLE}, f"第二位用户日历活动不正确：{sorted(events)}")
    require(expected_count == "1", f"第二位用户导出数量应为 1，实际为 {expected_count!r}。")
    event = events[OTHER_TITLE][0]
    require(event.decoded("DTSTART").strftime("%H:%M") == "14:00", "第二位用户活动开始时间不正确。")
    require(event.decoded("DTEND").strftime("%H:%M") == "15:30", "第二位用户活动结束时间不正确。")


def main() -> None:
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="favorite-calendar-smoke-", dir=temporary_root) as temporary:
        temporary_path = Path(temporary)
        database = temporary_path / "campus.sqlite3"
        first_download = temporary_path / "first.ics"
        repeated_download = temporary_path / "repeated.ics"
        other_download = temporary_path / "other.ics"
        after_unfavorite_download = temporary_path / "after-unfavorite.ics"
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        process = start_server(database, port)
        try:
            wait_for_server(process, base_url)
            event_ids = create_sample_events(database)
            overnight_id = event_ids[OVERNIGHT_TITLE]
            undetermined_id = event_ids[UNDETERMINED_TITLE]
            other_id = event_ids[OTHER_TITLE]

            favorite_pairs = (
                (STUDENT_ID, overnight_id),
                (STUDENT_ID, undetermined_id),
                (OTHER_STUDENT_ID, other_id),
            )
            for student_id, event_id in favorite_pairs:
                status, response = request_json(
                    base_url,
                    f"/api/campus-events/{event_id}/favorite",
                    method="POST",
                    body={"student_id": student_id},
                )
                require(status == 200 and response.get("item", {}).get("is_favorite") is True,
                        f"{student_id} 收藏活动失败。")

            status, headers, first_calendar = download_calendar(base_url, STUDENT_ID, first_download)
            overnight_uid = expect_overnight_and_undetermined(
                first_calendar,
                first_download.read_text(encoding="utf-8"),
                headers.get("X-Exported-Count", ""),
            )
            _, repeated_headers, repeated_calendar = download_calendar(base_url, STUDENT_ID, repeated_download)
            require(repeated_headers.get("X-Exported-Count") == "2", "重复导出数量不正确。")
            repeated_events = events_by_title(repeated_calendar)
            require(decoded_text(repeated_events[OVERNIGHT_TITLE][0], "UID") == overnight_uid,
                    "同一活动重复导出的 UID 不稳定。")

            _, other_headers, other_calendar = download_calendar(base_url, OTHER_STUDENT_ID, other_download)
            expect_other_student(other_calendar, other_headers.get("X-Exported-Count", ""))
            require(OVERNIGHT_TITLE not in events_by_title(other_calendar), "用户收藏未隔离。")

            # Explicit event_ids must select only the requested favorites.
            _, selected_headers, selected_calendar = download_calendar(
                base_url,
                STUDENT_ID,
                temporary_path / "selected.ics",
                event_ids=[overnight_id, undetermined_id],
            )
            require(selected_headers.get("X-Exported-Count") == "2", "按 event_ids 导出数量不正确。")
            require(
                set(events_by_title(selected_calendar)) == {OVERNIGHT_TITLE, UNDETERMINED_TITLE},
                "按 event_ids 导出内容不正确。",
            )

            status, response = request_json(
                base_url,
                f"/api/campus-events/{overnight_id}/favorite",
                method="DELETE",
                params={"student_id": STUDENT_ID},
            )
            require(status == 200 and response.get("item", {}).get("is_favorite") is False, "取消收藏失败。")
            _, after_headers, after_calendar = download_calendar(base_url, STUDENT_ID, after_unfavorite_download)
            require(after_headers.get("X-Exported-Count") == "1", "取消收藏后导出数量不正确。")
            require(set(events_by_title(after_calendar)) == {UNDETERMINED_TITLE}, "取消收藏后活动仍在日历中。")
            _, other_after_headers, other_after_calendar = download_calendar(
                base_url, OTHER_STUDENT_ID, temporary_path / "other-after.ics"
            )
            expect_other_student(other_after_calendar, other_after_headers.get("X-Exported-Count", ""))
        finally:
            stop_server(process)

    print("真实校园活动收藏日历下载、时区、跨日/待定时间、中文、UID、URL、取消收藏及用户隔离验证通过。")


if __name__ == "__main__":
    main()
