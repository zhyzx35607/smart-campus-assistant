"""启动真实课表页面，下载 ICS 并核对演示学期安排。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def unfold_ics(content: str) -> list[str]:
    lines: list[str] = []
    for line in content.replace("\r\n", "\n").split("\n"):
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        elif line:
            lines.append(line)
    return lines


def components(lines: list[str], name: str) -> list[list[str]]:
    result: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if line == f"BEGIN:{name}":
            current = []
        elif line == f"END:{name}" and current is not None:
            result.append(current)
            current = None
        elif current is not None:
            current.append(line)
    return result


def unescape_ics(value: str) -> str:
    return value.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def properties(component: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for line in component:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        result.setdefault(key, []).append(unescape_ics(value))
    return result


def check_local_calendar(calendar_path: Path) -> None:
    lines = unfold_ics(calendar_path.read_text(encoding="utf-8"))
    if "TZID:Asia/Shanghai" not in lines or "X-WR-TIMEZONE:Asia/Shanghai" not in lines:
        raise RuntimeError("本地样例 ICS 未包含 Asia/Shanghai 时区。")
    events = [properties(item) for item in components(lines, "VEVENT")]
    if len(events) != 58:
        raise RuntimeError(f"本地样例应导出 58 场课程，实际为 {len(events)} 场。")

    by_title: dict[str, list[dict[str, list[str]]]] = {}
    for event in events:
        by_title.setdefault(event["SUMMARY"][0], []).append(event)
        if not any(key == "DTSTART;TZID=Asia/Shanghai" for key in event):
            raise RuntimeError("本地样例课程 DTSTART 缺少 Asia/Shanghai 时区。")
        if not any(key == "DTEND;TZID=Asia/Shanghai" for key in event):
            raise RuntimeError("本地样例课程 DTEND 缺少 Asia/Shanghai 时区。")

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
        stamp = date_value.replace("-", "")
        event = next(
            (item for item in by_title.get(title, [])
             if item.get("DTSTART;TZID=Asia/Shanghai", [""])[0].startswith(stamp + "T")),
            None,
        )
        if event is None:
            raise RuntimeError(f"本地样例缺少课程事件：{title} {date_value}")
        if event.get("DTSTART;TZID=Asia/Shanghai") != [stamp + "T" + start.replace(":", "") + "00"]:
            raise RuntimeError(f"本地样例 {title} {date_value} 开始时间或时区不符。")
        if event.get("DTEND;TZID=Asia/Shanghai") != [stamp + "T" + end.replace(":", "") + "00"]:
            raise RuntimeError(f"本地样例 {title} {date_value} 结束时间或时区不符。")
        if event.get("LOCATION") != [location]:
            raise RuntimeError(f"本地样例 {title} {date_value} 教室不符：{event.get('LOCATION')}")

    expect_event("Introduction to Computing", "2026-09-07", "09:00", "10:30", "North Hall 204")
    expect_event("Physics Seminar", "2026-10-01", "15:00", "16:30", "East Hall 110")
    expect_event("Academic Writing", "2026-12-18", "09:30", "11:00", "Library 2F")
    if any(
        item.get("DTSTART;TZID=Asia/Shanghai", [""])[0].startswith("20261221T")
        for item in by_title["Introduction to Computing"]
    ):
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

    lines = unfold_ics(calendar_path.read_text(encoding="utf-8"))
    if "TZID:Asia/Shanghai" not in lines:
        raise RuntimeError("ICS 未包含 Asia/Shanghai 时区定义。")
    events = [properties(item) for item in components(lines, "VEVENT")]
    alarms = components(lines, "VALARM")
    if len(events) != 39:
        raise RuntimeError(f"学期事件应为 39 场，实际为 {len(events)} 场。")
    if len(alarms) != len(events):
        raise RuntimeError(f"应为每场课程设置一次提醒，实际提醒数为 {len(alarms)}。")
    if any("TRIGGER:-PT30M" not in alarm for alarm in alarms):
        raise RuntimeError("ICS 未将每场课程的提醒设置为提前 30 分钟。")

    by_title: dict[str, list[dict[str, list[str]]]] = {}
    for event in events:
        by_title.setdefault(event["SUMMARY"][0], []).append(event)
        if not any(key == "DTSTART;TZID=Asia/Shanghai" for key in event):
            raise RuntimeError("课程 DTSTART 缺少 Asia/Shanghai 时区。")
        if not any(key == "DTEND;TZID=Asia/Shanghai" for key in event):
            raise RuntimeError("课程 DTEND 缺少 Asia/Shanghai 时区。")

    expected_counts = {"数据素养": 15, "星图设计": 8, "协作写作": 8, "数字叙事": 8}
    if {title: len(by_title.get(title, [])) for title in expected_counts} != expected_counts:
        raise RuntimeError("课程事件数量与演示课表中的单双周、指定周次或停课记录不符。")

    def dated(title: str, date_value: str) -> dict[str, list[str]] | None:
        stamp = date_value.replace("-", "")
        return next((event for event in by_title.get(title, [])
                     if any(value.startswith(stamp + "T") for key, values in event.items()
                            if key.startswith("DTSTART;TZID=") for value in values)), None)

    def expect_event(title: str, date_value: str, start: str, end: str, location: str) -> None:
        event = dated(title, date_value)
        if event is None:
            raise RuntimeError(f"缺少课程事件：{title} {date_value}")
        start_key = next(key for key in event if key.startswith("DTSTART;TZID="))
        end_key = next(key for key in event if key.startswith("DTEND;TZID="))
        if not event[start_key][0].endswith(start.replace(":", "") + "00"):
            raise RuntimeError(f"{title} {date_value} 开始时间不符：{event[start_key]}")
        if not event[end_key][0].endswith(end.replace(":", "") + "00"):
            raise RuntimeError(f"{title} {date_value} 结束时间不符：{event[end_key]}")
        if event.get("LOCATION") != [location]:
            raise RuntimeError(f"{title} {date_value} 地点不符：{event.get('LOCATION')}")

    expect_event("数据素养", "2026-09-07", "09:00", "10:30", "星轨教学楼 101")
    expect_event("星图设计", "2026-09-09", "14:00", "15:30", "星轨教学楼 204")
    expect_event("数字叙事", "2026-09-15", "13:00", "14:30", "晨光教学楼 302")
    expect_event("协作写作", "2026-10-02", "10:00", "11:30", "晨光教学楼 201")
    expect_event("数据素养", "2026-10-06", "09:00", "10:30", "星轨教学楼 101")
    if dated("数据素养", "2026-10-05") or dated("数据素养", "2026-11-02"):
        raise RuntimeError("ICS 未正确应用 10 月调课或 11 月停课记录。")

    def teaching_week(event: dict[str, list[str]]) -> int:
        stamp = next(value for key, values in event.items() if key.startswith("DTSTART;TZID=") for value in values)
        month = stamp[4:6]
        day = stamp[6:8]
        actual_date = f"2026-{month}-{day}"
        return (date.fromisoformat(actual_date) - date.fromisoformat("2026-09-07")).days // 7 + 1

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
