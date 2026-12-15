#!/usr/bin/env python3
"""Exercise the real timetable calendar export and validate its downloaded ICS."""

from __future__ import annotations

import argparse
import json
import os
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
WEB = ROOT / "web-h5"
E2E = WEB / "e2e"

E2E_SOURCE = r'''import { expect, test } from '@playwright/test'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'

test('downloads the real timetable calendar and captures its export state', async ({ page }) => {
  const calendarPath = process.env.TIMETABLE_CALENDAR_SMOKE_ICS_OUTPUT
  const schedulePath = process.env.TIMETABLE_CALENDAR_SMOKE_SCHEDULE_OUTPUT
  const screenshotPath = process.env.TIMETABLE_CALENDAR_SMOKE_SCREENSHOT_OUTPUT
  if (!calendarPath || !schedulePath || !screenshotPath) {
    throw new Error('Missing timetable calendar smoke artifact paths.')
  }

  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  const scheduleResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar'
      && url.searchParams.get('student_id') === 'demo-001'
      && response.request().method() === 'GET'
  })
  await page.goto('/?route=class-timetable')
  const scheduleResponse = await scheduleResponsePromise
  expect(scheduleResponse.ok()).toBeTruthy()
  const schedule = await scheduleResponse.json()
  await mkdir(dirname(schedulePath), { recursive: true })
  await writeFile(schedulePath, JSON.stringify(schedule, null, 2), 'utf8')

  await expect(page.locator('#ct-personal-content')).toBeVisible()
  const reminder = page.locator('#ct-reminder')
  await expect(reminder).toBeVisible()
  await reminder.selectOption('30')

  const exportResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/export'
      && response.request().method() === 'POST'
  })
  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const [exportResponse, download] = await Promise.all([exportResponsePromise, downloadPromise])
  expect(exportResponse.ok()).toBeTruthy()
  expect(exportResponse.headers()['content-type']).toMatch(/^text\/calendar(?:;|$)/i)
  expect(exportResponse.request().postDataJSON()).toEqual({
    student_id: 'demo-001',
    reminder_minutes: 30,
  })
  expect(download.suggestedFilename()).toMatch(/\.ics$/)

  await mkdir(dirname(calendarPath), { recursive: true })
  await download.saveAs(resolve(calendarPath))
  expect(await readFile(calendarPath, 'utf8')).toBe(await exportResponse.text())
  await expect(page.locator('#ct-personal-export-status')).toContainText('提前 30 分钟')
  await page.screenshot({ path: screenshotPath, fullPage: true })
  expect(pageErrors).toEqual([])
})
'''


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request_json(base_url: str, path: str, *, method: str = "GET", payload=None):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        f"{base_url}{path}",
        data=body,
        method=method,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        raw = error.read().decode("utf-8")
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = raw
        return error.code, detail


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_path.read_text(encoding='utf-8')}")
        try:
            status, payload = request_json(base_url, "/api/health")
            if status == 200 and payload.get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 服务超时：\n{log_path.read_text(encoding='utf-8')}")


def event_start(event) -> datetime:
    value = event.decoded("DTSTART")
    if not isinstance(value, datetime):
        raise TypeError(f"课程 DTSTART 不是日期时间：{event.get('SUMMARY')}")
    return value


def events_by_title(calendar: Calendar) -> dict[str, list]:
    result: dict[str, list] = {}
    for event in calendar.walk("VEVENT"):
        result.setdefault(str(event.get("SUMMARY", "")), []).append(event)
    return result


def dated(by_title: dict[str, list], title: str, date_value: str):
    expected_date = date.fromisoformat(date_value)
    return next(
        (event for event in by_title.get(title, []) if event_start(event).date() == expected_date),
        None,
    )


def expect_event_timezone(event) -> None:
    for property_name in ("DTSTART", "DTEND"):
        value = event.get(property_name)
        if value is None or value.params.get("TZID") != "Asia/Shanghai":
            raise RuntimeError(f"课程 {property_name} 缺少 Asia/Shanghai 时区。")
        if event.decoded(property_name).utcoffset() != timedelta(hours=8):
            raise RuntimeError(f"课程 {property_name} 的时区偏移不是 +08:00。")


def check_export(schedule_path: Path, calendar_path: Path) -> None:
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    term = schedule["semester"]
    if (term["start"], term["end"], term["time_zone"]) != (
        "2026-09-07", "2026-12-25", "Asia/Shanghai"
    ):
        raise RuntimeError(f"演示学期信息不符：{term}")
    if len(schedule["courses"]) != 4 or len(schedule["adjustments"]) != 2:
        raise RuntimeError("真实课表接口未返回四门课程和两条调课/停课记录。")

    calendar = Calendar.from_ical(calendar_path.read_bytes())
    zones = [str(item.get("TZID", "")) for item in calendar.walk("VTIMEZONE")]
    if "Asia/Shanghai" not in zones or str(calendar.get("X-WR-TIMEZONE", "")) != "Asia/Shanghai":
        raise RuntimeError("ICS 未包含 Asia/Shanghai 时区定义。")

    events = calendar.walk("VEVENT")
    if len(events) != 39:
        raise RuntimeError(f"学期事件应为 39 场，实际为 {len(events)} 场。")
    term_start = date.fromisoformat(term["start"])
    term_end = date.fromisoformat(term["end"])
    for event in events:
        if not term_start <= event_start(event).date() <= term_end:
            raise RuntimeError("ICS 包含导出学期范围以外的课程事件。")
        expect_event_timezone(event)

    alarms = [alarm for event in events for alarm in event.walk("VALARM")]
    if len(alarms) != len(events):
        raise RuntimeError(f"应为每场课程设置一次提醒，实际提醒数为 {len(alarms)}。")
    if any(alarm.decoded("TRIGGER") != timedelta(minutes=-30) for alarm in alarms):
        raise RuntimeError("ICS 未将每场课程的提醒设置为提前 30 分钟。")

    by_title = events_by_title(calendar)
    expected_counts = {"数据素养": 15, "星图设计": 8, "协作写作": 8, "数字叙事": 8}
    if {title: len(items) for title, items in by_title.items()} != expected_counts:
        raise RuntimeError("课程事件数量与演示课表中的单双周或停课记录不符。")

    def expect_event(title: str, date_value: str, start: str, end: str, location: str) -> None:
        event = dated(by_title, title, date_value)
        if event is None:
            raise RuntimeError(f"缺少课程事件：{title} {date_value}")
        if event_start(event).strftime("%H:%M") != start:
            raise RuntimeError(f"{title} {date_value} 开始时间不符。")
        if event.decoded("DTEND").strftime("%H:%M") != end:
            raise RuntimeError(f"{title} {date_value} 结束时间不符。")
        if str(event.get("LOCATION", "")) != location:
            raise RuntimeError(f"{title} {date_value} 地点不符：{event.get('LOCATION')}")

    expect_event("数据素养", "2026-09-07", "09:00", "10:30", "星轨教学楼 101")
    expect_event("协作写作", "2026-10-02", "10:00", "11:30", "晨光教学楼 201")
    expect_event("数据素养", "2026-10-06", "09:00", "10:30", "星轨教学楼 101")
    expect_event("数字叙事", "2026-12-22", "13:00", "14:30", "晨光教学楼 302")
    if dated(by_title, "数据素养", "2026-10-05") or dated(by_title, "数据素养", "2026-11-02"):
        raise RuntimeError("ICS 未正确应用 10 月调课或 11 月停课记录。")

    def teaching_week(event) -> int:
        return (event_start(event).date() - term_start).days // 7 + 1

    if any(teaching_week(event) % 2 != 1 for event in by_title["星图设计"]):
        raise RuntimeError("单周课程出现在偶数教学周。")
    for title in ("协作写作", "数字叙事"):
        if any(teaching_week(event) % 2 != 0 for event in by_title[title]):
            raise RuntimeError(f"{title} 双周课程出现在奇数教学周。")
    selected_weeks = sorted(teaching_week(event) for event in by_title["数字叙事"])
    if selected_weeks != list(range(2, 17, 2)):
        raise RuntimeError(f"指定周次课程实际出现在第 {selected_weeks} 周。")


def run_smoke(output: Path, preserve_artifacts: bool) -> None:
    output.mkdir(parents=True, exist_ok=True)
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        raise RuntimeError("请先在 web-h5 目录运行 npm install。")

    api_port = available_port()
    web_port = available_port()
    environment = os.environ.copy()
    environment["CAMPUS_API_PORT"] = str(api_port)
    environment["CAMPUS_WEB_PORT"] = str(web_port)
    schedule_path = output / "schedule.json"
    calendar_path = output / "timetable.ics"
    screenshot_path = output / "timetable-export.png"
    environment["TIMETABLE_CALENDAR_SMOKE_ICS_OUTPUT"] = str(calendar_path)
    environment["TIMETABLE_CALENDAR_SMOKE_SCHEDULE_OUTPUT"] = str(schedule_path)
    environment["TIMETABLE_CALENDAR_SMOKE_SCREENSHOT_OUTPUT"] = str(screenshot_path)

    with tempfile.TemporaryDirectory(prefix="timetable-calendar-smoke-") as database_directory:
        environment["CAMPUS_DB_PATH"] = str(Path(database_directory) / "campus.sqlite3")
        spec_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".spec.ts", prefix="smoke-timetable-calendar-export-",
                dir=E2E, delete=False,
            ) as spec_file:
                spec_file.write(E2E_SOURCE)
                spec_path = Path(spec_file.name)
            subprocess.run(
                [
                    "npx", "playwright", "test", str(spec_path.relative_to(WEB)),
                    "--output", str(output / "playwright-results"),
                ],
                cwd=WEB,
                env=environment,
                check=True,
            )
        finally:
            if spec_path is not None:
                spec_path.unlink(missing_ok=True)

    check_export(schedule_path, calendar_path)
    if not screenshot_path.is_file() or screenshot_path.stat().st_size == 0:
        raise RuntimeError("浏览器未生成课表导出截图。")
    print("真实课表页面已下载并验证 ICS：39 场事件、单双周、调课/停课、跨月日期、时区和 30 分钟提醒均符合预期。")
    if preserve_artifacts:
        print(f"课表 ICS：{calendar_path}")
        print(f"浏览器截图：{screenshot_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="验证真实课表页面的学期日历导出。")
    parser.add_argument(
        "--launch",
        action="store_true",
        help="启动真实 API/Web 服务并执行 Playwright 冒烟测试。",
    )
    arguments = parser.parse_args()
    if not arguments.launch:
        parser.error("请使用 --launch 启动真实服务并执行 Playwright 冒烟测试。")

    output_directory = os.environ.get("TIMETABLE_CALENDAR_SMOKE_OUTPUT_DIR")
    if output_directory:
        run_smoke(Path(output_directory).expanduser().resolve(), preserve_artifacts=True)
        return

    with tempfile.TemporaryDirectory(prefix="timetable-calendar-smoke-") as temporary:
        run_smoke(Path(temporary), preserve_artifacts=False)


if __name__ == "__main__":
    main()
