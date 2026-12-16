"""启动真实课表页面，下载 ICS 并核对演示学期安排。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from icalendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def parse_calendar(calendar_path: Path) -> Calendar:
    return Calendar.from_ical(calendar_path.read_bytes())


def events_by_title(calendar: Calendar) -> dict[str, list]:
    result: dict[str, list] = {}
    for event in calendar.walk("VEVENT"):
        result.setdefault(str(event.get("SUMMARY", "")), []).append(event)
    return result


def event_start(event) -> datetime:
    value = event.decoded("DTSTART")
    if not isinstance(value, datetime):
        raise RuntimeError(f"课程 DTSTART 不是日期时间：{event.get('SUMMARY')}")
    return value


def dated(by_title: dict[str, list], title: str, date_value: str):
    expected_date = date.fromisoformat(date_value)
    return next((item for item in by_title.get(title, [])
                 if event_start(item).date() == expected_date), None)


def expect_event_timezone(event) -> None:
    for property_name in ("DTSTART", "DTEND"):
        value = event.get(property_name)
        if value is None or value.params.get("TZID") != "Asia/Shanghai":
            raise RuntimeError(f"课程 {property_name} 缺少 Asia/Shanghai 时区。")
        if event.decoded(property_name).utcoffset() != timedelta(hours=8):
            raise RuntimeError(f"课程 {property_name} 的时区偏移不是 +08:00。")


def expect_calendar_timezone(calendar: Calendar) -> None:
    zones = [str(item.get("TZID", "")) for item in calendar.walk("VTIMEZONE")]
    if "Asia/Shanghai" not in zones or str(calendar.get("X-WR-TIMEZONE", "")) != "Asia/Shanghai":
        raise RuntimeError("ICS 未包含 Asia/Shanghai 时区定义。")


def check_local_calendar(calendar_path: Path) -> None:
    calendar = parse_calendar(calendar_path)
    expect_calendar_timezone(calendar)
    events = calendar.walk("VEVENT")
    if len(events) != 58:
        raise RuntimeError(f"本地样例应导出 58 场课程，实际为 {len(events)} 场。")

    by_title = events_by_title(calendar)
    for event in events:
        expect_event_timezone(event)

    expected_counts = {
        "Introduction to Computing": 14,
        "Calculus II": 14,
        "Data Structures Lab": 8,
        "Physics Seminar": 7,
        "Academic Writing": 15,
    }
    if {title: len(by_title.get(title, [])) for title in expected_counts} != expected_counts:
        raise RuntimeError("本地样例 ICS 课程数量、单双周或停课日期不符。")

    def expect_event(title: str, date_value: str, start: str, end: str, location: str) -> None:
        event = dated(by_title, title, date_value)
        if event is None:
            raise RuntimeError(f"本地样例缺少课程事件：{title} {date_value}")
        if event_start(event).strftime("%H:%M") != start:
            raise RuntimeError(f"本地样例 {title} {date_value} 开始时间或时区不符。")
        if event.decoded("DTEND").strftime("%H:%M") != end:
            raise RuntimeError(f"本地样例 {title} {date_value} 结束时间或时区不符。")
        if str(event.get("LOCATION", "")) != location:
            raise RuntimeError(f"本地样例 {title} {date_value} 教室不符：{event.get('LOCATION')}")

    expect_event("Introduction to Computing", "2026-09-07", "09:00", "10:30", "North Hall 204")
    expect_event("Physics Seminar", "2026-10-01", "15:00", "16:30", "East Hall 110")
    expect_event("Academic Writing", "2026-12-18", "09:30", "11:00", "Library 2F")
    if any(event_start(item).date() > date(2026, 12, 20) for item in by_title["Introduction to Computing"]):
        raise RuntimeError("本地样例导出了学期结束日之后的课程。")


def check_calendar(schedule_path: Path, calendar_path: Path) -> None:
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    term = schedule["semester"]
    if (term["start"], term["end"], term["time_zone"]) != (
        "2026-09-07", "2026-12-25", "Asia/Shanghai"
    ):
        raise RuntimeError(f"演示学期信息不符：{term}")
    if len(schedule["courses"]) != 4 or len(schedule["adjustments"]) != 2:
        raise RuntimeError("真实课表接口未返回四门课程和两条调课/停课记录。")

    calendar = parse_calendar(calendar_path)
    expect_calendar_timezone(calendar)
    events = calendar.walk("VEVENT")
    if len(events) != 39:
        raise RuntimeError(f"学期事件应为 39 场，实际为 {len(events)} 场。")
    term_start = date.fromisoformat(term["start"])
    term_end = date.fromisoformat(term["end"])
    if any(not term_start <= event_start(event).date() <= term_end for event in events):
        raise RuntimeError("ICS 包含导出学期范围以外的课程事件。")
    alarms = [alarm for event in events for alarm in event.walk("VALARM")]
    if len(alarms) != len(events):
        raise RuntimeError(f"应为每场课程设置一次提醒，实际提醒数为 {len(alarms)}。")
    if any(alarm.decoded("TRIGGER") != timedelta(minutes=-30) for alarm in alarms):
        raise RuntimeError("ICS 未将每场课程的提醒设置为提前 30 分钟。")

    by_title = events_by_title(calendar)
    for event in events:
        expect_event_timezone(event)

    expected_counts = {"数据素养": 15, "星图设计": 8, "协作写作": 8, "数字叙事": 8}
    if {title: len(items) for title, items in by_title.items()} != expected_counts:
        raise RuntimeError("课程事件数量与演示课表中的单双周、指定周次或停课记录不符。")

    def expect_event(title: str, date_value: str, start: str, end: str, location: str) -> None:
        event = dated(by_title, title, date_value)
        if event is None:
            raise RuntimeError(f"缺少课程事件：{title} {date_value}")
        if event_start(event).strftime("%H:%M") != start:
            raise RuntimeError(f"{title} {date_value} 开始时间不符：{event.get('DTSTART')}")
        if event.decoded("DTEND").strftime("%H:%M") != end:
            raise RuntimeError(f"{title} {date_value} 结束时间不符：{event.get('DTEND')}")
        if str(event.get("LOCATION", "")) != location:
            raise RuntimeError(f"{title} {date_value} 地点不符：{event.get('LOCATION')}")

    expect_event("数据素养", "2026-09-07", "09:00", "10:30", "星轨教学楼 101")
    expect_event("星图设计", "2026-09-09", "14:00", "15:30", "星轨教学楼 204")
    expect_event("数字叙事", "2026-09-15", "13:00", "14:30", "晨光教学楼 302")
    expect_event("协作写作", "2026-10-02", "10:00", "11:30", "晨光教学楼 201")
    expect_event("数据素养", "2026-10-06", "09:00", "10:30", "星轨教学楼 101")
    if dated(by_title, "数据素养", "2026-10-05") or dated(by_title, "数据素养", "2026-11-02"):
        raise RuntimeError("ICS 未正确应用 10 月调课或 11 月停课记录。")

    def teaching_week(event) -> int:
        return (event_start(event).date() - date(2026, 9, 7)).days // 7 + 1

    if any(teaching_week(event) % 2 != 1 for event in by_title["星图设计"]):
        raise RuntimeError("单周课程出现在偶数教学周。")
    for title in ("协作写作", "数字叙事"):
        if any(teaching_week(event) % 2 != 0 for event in by_title[title]):
            raise RuntimeError(f"{title} 双周课程出现在奇数教学周。")
    selected_weeks = sorted(teaching_week(event) for event in by_title["数字叙事"])
    if selected_weeks != list(range(2, 17, 2)):
        raise RuntimeError(f"指定周次课程实际出现在第 {selected_weeks} 周。")

    print("真实课表接口返回学期、课程和调课记录，下载 ICS 的 39 场课程、单双周、指定周次、跨月日期、时段、地点、时区和 30 分钟提醒均符合预期。")


def main() -> None:
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        raise RuntimeError("请先在 web-h5 目录运行 npm install。")

    api_port = available_port()
    web_port = available_port()
    environment = os.environ.copy()
    environment["CAMPUS_API_PORT"] = str(api_port)
    environment["CAMPUS_WEB_PORT"] = str(web_port)
    with tempfile.TemporaryDirectory(prefix="course-calendar-smoke-") as directory:
        output = Path(directory)
        environment["CAMPUS_DB_PATH"] = str(output / "campus.sqlite3")
        environment["COURSE_CALENDAR_SMOKE_OUTPUT"] = str(output / "calendar.ics")
        environment["COURSE_CALENDAR_SMOKE_SCHEDULE"] = str(output / "schedule.json")
        environment["COURSE_CALENDAR_SMOKE_LOCAL_OUTPUT"] = str(output / "local-calendar.ics")
        environment["COURSE_CALENDAR_SMOKE_MISSING_TIME_OUTPUT"] = str(output / "missing-time.ics")
        environment["COURSE_CALENDAR_SMOKE_EMPTY_CALENDAR_OUTPUT"] = str(output / "empty-calendar.ics")
        subprocess.run(
            [
                "npx", "playwright", "test",
                "e2e/course-calendar-export.spec.ts", "e2e/class-timetable.spec.ts",
                "--output", str(output / "playwright-results"),
            ],
            cwd=WEB,
            env=environment,
            check=True,
        )
        check_calendar(output / "schedule.json", output / "calendar.ics")
        check_local_calendar(output / "local-calendar.ics")
        if os.environ.get("COURSE_CALENDAR_SMOKE_KEEP_ICS"):
            preserved_path = Path(tempfile.gettempdir()) / "course-calendar-smoke.ics"
            shutil.copyfile(output / "calendar.ics", preserved_path)
            print(f"真实下载的课表 ICS 已保留到：{preserved_path}")


if __name__ == "__main__":
    main()
