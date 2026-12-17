"""Run real HTTP smoke checks for personal next-class lookup."""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
TERM_START = "2026-09-07"
TERM_END = "2026-09-20"
TIME_ZONE = "Asia/Shanghai"


class MutableClock:
    def __init__(self, value: str):
        self.value = datetime.fromisoformat(value)

    def __call__(self) -> datetime:
        return self.value

    def set(self, value: str) -> None:
        self.value = datetime.fromisoformat(value)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=5) as response:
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
    with urlopen(request, timeout=5) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象：{url}")
    return result


def wait_for_api(process: uvicorn.Server, thread: threading.Thread, base_url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not thread.is_alive():
            raise RuntimeError("Uvicorn 服务提前退出。")
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    process.should_exit = True
    raise RuntimeError("等待 Uvicorn 服务启动超时。")


def insert_calendar(
    store,
    student_id: str,
    courses: list[tuple],
    name: str,
    term_end: str = TERM_END,
) -> None:
    with store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (student_id, name, TERM_START, term_end, TIME_ZONE),
        )
        for course in courses:
            course_id, title, weekday, start, end, pattern, location = course
            room_id = f"smoke-next-room-{course_id}"
            building, classroom = location
            db.execute(
                "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
                (room_id, building, classroom, 40),
            )
            db.execute(
                "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, student_id, weekday, "course", title, room_id, start, end, None),
            )
            db.execute(
                "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) "
                "VALUES (?, ?, ?)",
                (course_id, "1-2" if pattern == "weekly" else "", None if pattern == "weekly" else pattern),
            )


def chat(base_url: str, student_id: str, message: str) -> dict:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": message, "student_id": student_id},
    )
    if not isinstance(result.get("answer"), str) or not result["answer"].strip():
        raise RuntimeError(f"/api/chat 未返回非空 answer：{result}")
    return result


def check_today_and_next_day(base_url: str, clock: MutableClock) -> None:
    student_id = "smoke-next-main"
    clock.set("2026-09-07T08:30:00+08:00")
    today = chat(base_url, student_id, "下一节什么课")
    if today.get("tool") != "query_next_class":
        raise RuntimeError(f"下一节课请求未路由到 query_next_class：{today}")
    upcoming = (today.get("data") or {}).get("upcoming", [])
    if len(upcoming) != 1 or upcoming[0].get("title") != "今天的首节课程":
        raise RuntimeError(f"应返回今天最早的一节课：{today}")
    if (upcoming[0].get("date"), upcoming[0].get("start"), upcoming[0].get("end")) != (
        "2026-09-07", "09:00", "10:00"
    ):
        raise RuntimeError(f"今天课程日期或时间不符：{upcoming}")
    if upcoming[0].get("location") != "星轨教学楼 A101":
        raise RuntimeError(f"下一节课地点不符：{upcoming}")
    if any(value not in today["answer"] for value in ("2026-09-07", "今天的首节课程", "09:00", "A101")):
        raise RuntimeError(f"中文答复缺少明确日期、课程、时间或地点：{today['answer']}")

    clock.set("2026-09-07T17:00:00+08:00")
    next_day = chat(base_url, student_id, "我下一节什么课？")
    next_items = (next_day.get("data") or {}).get("upcoming", [])
    if len(next_items) != 1 or (next_items[0].get("title"), next_items[0].get("date")) != (
        "次日课程", "2026-09-08"
    ):
        raise RuntimeError(f"当天课程结束后应找到次日课程：{next_day}")

    clock.set("2026-09-07T08:30:00+08:00")
    other_student = chat(base_url, "smoke-next-other", "下一节什么课")
    other_items = (other_student.get("data") or {}).get("upcoming", [])
    if len(other_items) != 1 or other_items[0].get("title") != "其他学生的更早课程":
        raise RuntimeError(f"另一名学生应只读取自己的课程：{other_student}")
    if any(value not in other_student["answer"] for value in ("2026-09-07", "08:45", "晨光教学楼 B201")):
        raise RuntimeError(f"另一名学生答复缺少日期、时间或地点：{other_student['answer']}")
    if "其他学生的更早课程" in today["answer"] or "今天的首节课程" in other_student["answer"]:
        raise RuntimeError("下一节课查询泄漏了另一名学生的课表。")


def check_weekly_schedule_and_ics(base_url: str, clock: MutableClock) -> None:
    clock.set("2026-09-07T08:30:00+08:00")
    schedule = chat(base_url, "smoke-next-main", "请查询我的一周课表")
    items = (schedule.get("data") or {}).get("items")
    if schedule.get("tool") != "query_course_schedule" or not isinstance(items, list):
        raise RuntimeError(f"每周课表聊天接口未返回预期课程列表：{schedule}")
    if {item.get("title") for item in items} != {"今天的首节课程", "今天稍后课程", "次日课程"}:
        raise RuntimeError(f"每周课表课程集合不符：{items}")

    url = f"{base_url}/api/course-calendar/export?{urlencode({'student_id': 'smoke-next-main'})}"
    with urlopen(url, timeout=5) as response:
        content_type = response.headers.get_content_type()
        disposition = response.headers.get("Content-Disposition", "")
        ics = response.read().decode("utf-8-sig")
    if content_type != "text/calendar" or ".ics" not in disposition.casefold():
        raise RuntimeError(f"课表导出响应类型或文件名不符：{content_type}, {disposition!r}")
    if ics.count("BEGIN:VEVENT") != 6 or "Asia/Shanghai" not in ics:
        raise RuntimeError("ICS 未包含两周内的 6 节课及学期时区。")


def check_odd_even_weeks(base_url: str, clock: MutableClock) -> None:
    student_id = "smoke-next-parity"
    clock.set("2026-09-07T08:00:00+08:00")
    odd_week = chat(base_url, student_id, "下一节什么课")
    odd_items = (odd_week.get("data") or {}).get("upcoming", [])
    if [item.get("title") for item in odd_items] != ["单周课程"]:
        raise RuntimeError(f"第一教学周应只匹配单周课程：{odd_week}")

    clock.set("2026-09-14T08:00:00+08:00")
    even_week = chat(base_url, student_id, "下一节什么课")
    even_items = (even_week.get("data") or {}).get("upcoming", [])
    if len(even_items) != 1 or (even_items[0].get("title"), even_items[0].get("date")) != (
        "双周课程", "2026-09-14"
    ):
        raise RuntimeError(f"第二教学周应匹配双周课程：{even_week}")


def check_ongoing_overlap_and_conflicts(base_url: str, clock: MutableClock) -> None:
    student_id = "smoke-next-overlap"
    clock.set("2026-09-07T08:00:00+08:00")
    upcoming_conflict = chat(base_url, student_id, "下节课在哪")
    upcoming_items = (upcoming_conflict.get("data") or {}).get("upcoming", [])
    if {item.get("title") for item in upcoming_items} != {"重叠课程甲", "重叠课程乙"}:
        raise RuntimeError(f"最早时段冲突应同时列出两门课程：{upcoming_conflict}")
    expected_details = (
        ("重叠课程甲", "09:00", "10:30", "A301"),
        ("重叠课程乙", "09:30", "10:30", "A302"),
    )
    for title, start, end, room in expected_details:
        if not any(
            item.get("title") == title
            and item.get("start") == start
            and item.get("end") == end
            and item.get("location") == f"星轨教学楼 {room}"
            for item in upcoming_items
        ):
            raise RuntimeError(f"冲突课程的日期、时间或地点不符：{upcoming_conflict}")
        if any(value not in upcoming_conflict["answer"] for value in ("2026-09-07", title, start, room)):
            raise RuntimeError(f"冲突课程答复缺少日期、课程、时间或地点：{upcoming_conflict}")
    if "时间冲突" not in upcoming_conflict["answer"]:
        raise RuntimeError(f"最早时段冲突缺少冲突提醒：{upcoming_conflict}")

    clock.set("2026-09-07T09:45:00+08:00")
    result = chat(base_url, student_id, "下一节什么课")
    data = result.get("data") or {}
    if {item.get("title") for item in data.get("ongoing", [])} != {"重叠课程甲", "重叠课程乙"}:
        raise RuntimeError(f"应返回所有正在进行的重叠课程：{result}")
    if [item.get("title") for item in data.get("upcoming", [])] != ["稍后课程"]:
        raise RuntimeError(f"进行中课程之后的下一节课不符：{result}")
    if "时间冲突" not in result["answer"]:
        raise RuntimeError(f"重叠课程答复缺少冲突提醒：{result}")

    url = f"{base_url}/api/course-calendar/conflicts?{urlencode({'student_id': student_id})}"
    conflicts = get_json(url)
    if conflicts.get("conflict_count") != 2 or len(conflicts.get("conflicts", [])) != 2:
        raise RuntimeError(f"冲突接口应报告两个教学周的重叠：{conflicts}")
    for conflict in conflicts["conflicts"]:
        if {course.get("title") for course in conflict.get("courses", [])} != {
            "重叠课程甲", "重叠课程乙"
        }:
            raise RuntimeError(f"冲突接口返回的课程不符：{conflict}")


def check_empty_missing_location_and_no_future(base_url: str, clock: MutableClock) -> None:
    clock.set("2026-09-07T08:00:00+08:00")
    missing_location = chat(base_url, "smoke-next-no-location", "下一节什么课")
    missing_items = (missing_location.get("data") or {}).get("upcoming", [])
    if len(missing_items) != 1 or missing_items[0].get("location") != "地点未提供":
        raise RuntimeError(f"缺少地点时应明确标记，不应编造教室：{missing_location}")

    clock.set("2026-09-07T10:00:00+08:00")
    no_future = chat(base_url, "smoke-next-no-future", "下一节什么课")
    if (no_future.get("data") or {}).get("upcoming") != [] or "没有后续课程" not in no_future.get("answer", ""):
        raise RuntimeError(f"学期最后一节结束后应提示没有后续课程：{no_future}")

    clock.set("2026-09-07T08:00:00+08:00")
    empty = chat(base_url, "smoke-next-empty", "下一节什么课")
    if (empty.get("data") or {}).get("upcoming") != [] or not any(
        phrase in empty.get("answer", "") for phrase in ("没有课程", "暂无下一节课")
    ):
        raise RuntimeError(f"空课表应明确返回无课程提示：{empty}")

    missing_calendar = chat(base_url, "smoke-next-no-calendar", "下一节什么课")
    if missing_calendar.get("data") is not None or "尚未设置个人课表" not in missing_calendar.get("answer", ""):
        raise RuntimeError(f"未配置个人课表时应明确说明：{missing_calendar}")


def stop_server(server: uvicorn.Server, thread: threading.Thread) -> None:
    server.should_exit = True
    thread.join(timeout=5)
    if thread.is_alive():
        server.force_exit = True
        thread.join(timeout=5)


def run_smoke(database_path: Path, create_app) -> None:
    clock = MutableClock("2026-09-07T08:30:00+08:00")
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    app = create_app(database_path, clock=clock)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        wait_for_api(server, thread, base_url)
        store = app.state.store
        insert_calendar(
            store,
            "smoke-next-main",
            [
                (95001, "今天的首节课程", 1, "09:00", "10:00", "weekly", ("星轨教学楼", "A101")),
                (95002, "今天稍后课程", 1, "11:00", "12:00", "weekly", ("星轨教学楼", "A102")),
                (95003, "次日课程", 2, "08:30", "09:30", "weekly", ("晨光教学楼", "B202")),
            ],
            "下一节课主测试学期",
        )
        insert_calendar(
            store,
            "smoke-next-parity",
            [
                (95011, "单周课程", 1, "09:00", "10:00", "odd", ("星轨教学楼", "A201")),
                (95012, "双周课程", 1, "09:00", "10:00", "even", ("星轨教学楼", "A202")),
            ],
            "单双周测试学期",
        )
        insert_calendar(
            store,
            "smoke-next-overlap",
            [
                (95021, "重叠课程甲", 1, "09:00", "10:30", "weekly", ("星轨教学楼", "A301")),
                (95022, "重叠课程乙", 1, "09:30", "10:30", "weekly", ("星轨教学楼", "A302")),
                (95023, "稍后课程", 1, "11:00", "12:00", "weekly", ("星轨教学楼", "A303")),
            ],
            "重叠课程测试学期",
        )
        insert_calendar(
            store,
            "smoke-next-no-location",
            [(95031, "未安排地点课程", 1, "09:00", "10:00", "weekly", ("", ""))],
            "无地点测试学期",
        )
        insert_calendar(
            store,
            "smoke-next-no-future",
            [(95041, "本学期最后一节课", 1, "09:00", "10:00", "weekly", ("星轨教学楼", "A401"))],
            "无后续课程测试学期",
            term_end="2026-09-07",
        )
        insert_calendar(store, "smoke-next-empty", [], "空课表测试学期")
        insert_calendar(
            store,
            "smoke-next-other",
            [(95051, "其他学生的更早课程", 1, "08:45", "09:15", "weekly", ("晨光教学楼", "B201"))],
            "其他学生测试学期",
        )

        check_today_and_next_day(base_url, clock)
        check_weekly_schedule_and_ics(base_url, clock)
        check_odd_even_weeks(base_url, clock)
        check_ongoing_overlap_and_conflicts(base_url, clock)
        check_empty_missing_location_and_no_future(base_url, clock)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code} {error.url}: {detail}") from error
    finally:
        stop_server(server, thread)

    print("下一节课真实 HTTP 冒烟通过：日期、单双周、冲突、空课表、隔离和导出均符合预期。")


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from server.main import create_app

    with tempfile.TemporaryDirectory(
        prefix="campus-next-class-",
        dir=os.environ.get("TMPDIR"),
    ) as directory:
        run_smoke(Path(directory) / "smoke.sqlite3", create_app)


if __name__ == "__main__":
    main()
