"""Verify seeded course-calendar API and H5 ICS exports end to end."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "demo-001"
TIME_ZONE = "Asia/Shanghai"
WEEK = 2


def load_dependencies():
    try:
        from icalendar import Calendar
    except ImportError as error:
        raise RuntimeError(
            "缺少 Python 依赖 icalendar；请先运行 `python -m pip install icalendar`。"
        ) from error

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Python 依赖 Playwright；请先运行 `python -m pip install playwright`，"
            "再单独安装 Chromium：`python -m playwright install chromium`。"
        ) from error

    return Calendar, PlaywrightError, PlaywrightTimeoutError, sync_playwright


def evidence_directory() -> Path:
    configured = os.environ.get("TIMETABLE_ICS_SMOKE_EVIDENCE_DIR")
    if configured:
        destination = Path(configured).expanduser().resolve()
        destination.mkdir(parents=True, exist_ok=True)
    else:
        destination = Path(tempfile.mkdtemp(prefix="timetable-ics-export-smoke-"))
    print(f"冒烟证据目录：{destination}")
    return destination


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request_bytes(url: str, method: str = "GET", body: bytes | None = None):
    request = Request(url, data=body, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urlopen(request, timeout=10) as response:
            headers = {name.casefold(): value for name, value in response.headers.items()}
            return response.read(), headers
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {url} 返回 HTTP {error.code}：{detail}") from error
    except (OSError, URLError, TimeoutError) as error:
        raise RuntimeError(f"请求失败：{method} {url}：{error}") from error


def read_calendar(api_base_url: str) -> dict:
    payload, _ = request_bytes(f"{api_base_url}/api/course-calendar?student_id={STUDENT_ID}")
    return json.loads(payload)


def read_export(api_base_url: str, evidence_path: Path, *, week: int | None = None) -> bytes:
    if week is None:
        url = f"{api_base_url}/api/course-calendar/export"
        body = json.dumps(
            {"student_id": STUDENT_ID, "reminder_minutes": 30},
            ensure_ascii=False,
        ).encode("utf-8")
        payload, headers = request_bytes(url, "POST", body)
        output_path = evidence_path / "api-full-term.ics"
    else:
        url = f"{api_base_url}/api/course-calendar/export?student_id={STUDENT_ID}&week={week}"
        payload, headers = request_bytes(url)
        output_path = evidence_path / f"api-week-{week}.ics"
    if not headers.get("content-type", "").lower().startswith("text/calendar"):
        raise RuntimeError(f"ICS API 返回错误 Content-Type：{headers.get('content-type')}")
    output_path.write_bytes(payload)
    return payload


def verify_seeded_calendar(schedule: dict) -> None:
    term = schedule.get("semester", {})
    if (term.get("start"), term.get("end"), term.get("time_zone")) != (
        "2026-09-07", "2026-12-25", TIME_ZONE
    ):
        raise RuntimeError(f"demo-001 学期信息不符：{term}")
    courses = schedule.get("courses", [])
    if {course.get("title") for course in courses} != {"数据素养", "星图设计", "协作写作", "数字叙事"}:
        raise RuntimeError("demo-001 课表课程不符合预期。")
    adjustments = schedule.get("adjustments", [])
    if [item.get("action") for item in adjustments] != ["move", "cancel"]:
        raise RuntimeError("demo-001 应返回一条调课和一条停课记录。")


def parse_ics(Calendar, payload: bytes, label: str):
    try:
        return Calendar.from_ical(payload)
    except Exception as error:
        raise RuntimeError(f"{label} 不是可解析的 iCalendar 文件。") from error


def normalize_ics_dtstamp(payload: bytes) -> bytes:
    return re.sub(
        rb"(?m)^DTSTAMP:[0-9]{8}T[0-9]{6}Z",
        b"DTSTAMP:00000000T000000Z",
        payload,
    )


def event_start(event) -> datetime:
    value = event.decoded("DTSTART")
    if not isinstance(value, datetime):
        raise RuntimeError(f"课程 DTSTART 不是日期时间：{event.get('SUMMARY')}")
    return value


def validate_calendar_header(calendar, label: str) -> list:
    zones = [str(item.get("TZID", "")) for item in calendar.walk("VTIMEZONE")]
    if TIME_ZONE not in zones or str(calendar.get("X-WR-TIMEZONE", "")) != TIME_ZONE:
        raise RuntimeError(f"{label} 缺少 {TIME_ZONE} 时区定义。")
    events = calendar.walk("VEVENT")
    for event in events:
        for property_name in ("DTSTART", "DTEND"):
            value = event.get(property_name)
            if value is None or value.params.get("TZID") != TIME_ZONE:
                raise RuntimeError(f"{label} 事件缺少 {TIME_ZONE} 时区：{event.get('SUMMARY')}")
            if event.decoded(property_name).utcoffset() != timedelta(hours=8):
                raise RuntimeError(f"{label} 事件时区偏移不正确：{event.get('SUMMARY')}")
    return events


def verify_full_term_ics(Calendar, payload: bytes) -> None:
    calendar = parse_ics(Calendar, payload, "学期 ICS")
    events = validate_calendar_header(calendar, "学期 ICS")
    if len(events) != 39:
        raise RuntimeError(f"学期 ICS 应包含 39 场课程，实际为 {len(events)} 场。")
    counts: dict[str, int] = {}
    by_title: dict[str, list] = {}
    for event in events:
        title = str(event.get("SUMMARY", ""))
        counts[title] = counts.get(title, 0) + 1
        by_title.setdefault(title, []).append(event)
    expected = {"数据素养": 15, "星图设计": 8, "协作写作": 8, "数字叙事": 8}
    if counts != expected:
        raise RuntimeError(f"学期 ICS 课程计数不符：{counts}")
    alarms = [alarm for event in events for alarm in event.walk("VALARM")]
    if len(alarms) != len(events) or any(
        alarm.decoded("TRIGGER") != timedelta(minutes=-30) for alarm in alarms
    ):
        raise RuntimeError("学期 ICS 未为每场课程设置提前 30 分钟提醒。")
    dates = {(str(event.get("SUMMARY")), event_start(event).date()) for event in events}
    if ("数据素养", date(2026, 10, 5)) in dates or ("数据素养", date(2026, 11, 2)) in dates:
        raise RuntimeError("学期 ICS 未正确应用调课或停课日期。")
    if ("数据素养", date(2026, 10, 6)) not in dates:
        raise RuntimeError("学期 ICS 缺少 2026-10-06 调课后的数据素养课程。")


def verify_week_ics(Calendar, payload: bytes) -> None:
    calendar = parse_ics(Calendar, payload, f"第 {WEEK} 周 ICS")
    events = validate_calendar_header(calendar, f"第 {WEEK} 周 ICS")
    actual = {
        (
            str(event.get("SUMMARY")),
            event_start(event).strftime("%Y-%m-%d %H:%M"),
            event.decoded("DTEND").strftime("%Y-%m-%d %H:%M"),
            str(event.get("LOCATION", "")),
        )
        for event in events
    }
    expected = {
        ("数据素养", "2026-09-14 09:00", "2026-09-14 10:30", "星轨教学楼 101"),
        ("数字叙事", "2026-09-15 13:00", "2026-09-15 14:30", "晨光教学楼 302"),
        ("协作写作", "2026-09-18 10:00", "2026-09-18 11:30", "晨光教学楼 201"),
    }
    if actual != expected:
        raise RuntimeError(f"第 {WEEK} 周 ICS 课程不符：{actual}")


def read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def wait_for_http(process: subprocess.Popen, url: str, log_path: Path, label: str) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label} 服务提前退出：\n{read_log(log_path)}")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    response.read()
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 {label} 服务超时：\n{read_log(log_path)}")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.wait(timeout=5)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.wait()


def require_frontend_prerequisites() -> str:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("找不到 npm；请安装 Node.js/npm 后再运行该冒烟脚本。")
    if not (WEB_ROOT / "node_modules" / "vite" / "package.json").is_file():
        raise RuntimeError("找不到 web-h5 的依赖；请先在 `web-h5` 目录运行 `npm ci`。")
    return npm


def is_api_response(response, path: str, method: str, week: int | None = None) -> bool:
    parsed = urlparse(response.url)
    query = parse_qs(parsed.query)
    return (
        parsed.path == path
        and response.request.method == method
        and (week is None or query.get("week") == [str(week)])
    )


def run_smoke(evidence: Path, dependencies) -> None:
    Calendar, PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    npm = require_frontend_prerequisites()
    api_port = available_port()
    web_port = available_port()
    while web_port == api_port:
        web_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    web_base_url = f"http://127.0.0.1:{web_port}"
    frontend_url = f"{web_base_url}/?route=class-timetable#student_id={STUDENT_ID}"
    environment = {
        **os.environ,
        "CAMPUS_CORS_ORIGINS": web_base_url,
        "OPENAI_API_KEY": "",
        "VITE_API_BASE_URL": api_base_url,
    }
    api_log_path = evidence / "uvicorn.log"
    vite_log_path = evidence / "vite.log"
    api_process = None
    vite_process = None

    with tempfile.TemporaryDirectory(prefix="course-calendar-smoke-db-") as directory:
        environment["CAMPUS_DB_PATH"] = str(Path(directory) / "campus.sqlite3")
        with api_log_path.open("w", encoding="utf-8") as api_log, vite_log_path.open(
            "w", encoding="utf-8"
        ) as vite_log:
            try:
                api_process = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                    cwd=ROOT,
                    env=environment,
                    stdout=api_log,
                    stderr=subprocess.STDOUT,
                    start_new_session=os.name == "posix",
                )
                wait_for_http(api_process, f"{api_base_url}/api/health", api_log_path, "FastAPI")
                vite_process = subprocess.Popen(
                    [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"],
                    cwd=WEB_ROOT,
                    env=environment,
                    stdout=vite_log,
                    stderr=subprocess.STDOUT,
                    start_new_session=os.name == "posix",
                )
                wait_for_http(vite_process, web_base_url, vite_log_path, "Vite")

                schedule_before = read_calendar(api_base_url)
                verify_seeded_calendar(schedule_before)
                (evidence / "api-calendar-before.json").write_text(
                    json.dumps(schedule_before, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                full_term_api = read_export(api_base_url, evidence)
                weekly_api = read_export(api_base_url, evidence, week=WEEK)
                verify_full_term_ics(Calendar, full_term_api)
                verify_week_ics(Calendar, weekly_api)

                with sync_playwright() as playwright:
                    try:
                        browser = playwright.chromium.launch(headless=True)
                    except PlaywrightError as error:
                        raise RuntimeError(
                            "Playwright Chromium 不可用；请单独运行 `python -m playwright install chromium`。"
                            "冒烟脚本不会自动安装浏览器。"
                        ) from error
                    try:
                        context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
                        page = context.new_page()
                        page_errors: list[str] = []
                        page.on("pageerror", lambda error: page_errors.append(error.message))
                        with page.expect_response(
                            lambda response: is_api_response(response, "/api/course-calendar", "GET")
                        ) as schedule_response_info:
                            page.goto(frontend_url, wait_until="domcontentloaded", timeout=30_000)
                        schedule_response = schedule_response_info.value
                        if not schedule_response.ok or schedule_response.json() != schedule_before:
                            raise RuntimeError("H5 读取的课表与真实 API 返回的课表不一致。")
                        page.locator("#ct-personal-status").get_by_text(
                            "已读取当前学期 4 门课程"
                        ).wait_for(timeout=15_000)
                        page.locator("#ct-reminder").select_option("30")
                        with page.expect_response(
                            lambda response: is_api_response(response, "/api/course-calendar/export", "POST")
                        ) as full_response_info:
                            with page.expect_download(timeout=15_000) as full_download_info:
                                page.locator("#ct-export").click()
                        full_response = full_response_info.value
                        full_download = full_download_info.value
                        if not full_response.ok or normalize_ics_dtstamp(
                            full_response.body()
                        ) != normalize_ics_dtstamp(full_term_api):
                            raise RuntimeError("H5 学期导出 API 响应与直接 API 响应不一致。")
                        if full_response.request.post_data_json != {
                            "student_id": STUDENT_ID,
                            "reminder_minutes": 30,
                        }:
                            raise RuntimeError("H5 学期导出未使用 demo-001 和 30 分钟提醒。")
                        full_h5_path = evidence / "h5-full-term.ics"
                        full_download.save_as(str(full_h5_path))
                        if full_download.failure():
                            raise RuntimeError(f"H5 学期 ICS 下载失败：{full_download.failure()}")
                        full_h5_payload = full_h5_path.read_bytes()
                        if full_h5_payload != full_response.body():
                            raise RuntimeError("H5 学期 ICS 下载内容与 API 响应不一致。")
                        verify_full_term_ics(Calendar, full_h5_payload)
                        if not full_download.suggested_filename.casefold().endswith(".ics"):
                            raise RuntimeError(f"H5 学期下载文件名错误：{full_download.suggested_filename}")

                        week_selector = page.locator("#ct-server-week")
                        week_selector.wait_for(state="visible", timeout=10_000)
                        page.wait_for_function(
                            "() => { const select = document.querySelector('#ct-server-week'); return select && !select.disabled && select.options.length >= 2; }",
                            timeout=10_000,
                        )
                        week_selector.evaluate(f"(select) => {{ select.value = '{WEEK}' }}")
                        with page.expect_response(
                            lambda response: is_api_response(
                                response, "/api/course-calendar/export", "GET", WEEK
                            ),
                            timeout=15_000,
                        ) as week_response_info:
                            page.locator("#ct-week-preview-button").click()
                        week_response = week_response_info.value
                        if not week_response.ok or normalize_ics_dtstamp(
                            week_response.body()
                        ) != normalize_ics_dtstamp(weekly_api):
                            raise RuntimeError("H5 周预览 API 响应与直接 API 响应不一致。")
                        page.locator("#ct-week-preview-status").get_by_text(
                            "共 3 项课程安排。"
                        ).wait_for(timeout=10_000)
                        with page.expect_download(timeout=15_000) as week_download_info:
                            page.locator("#ct-week-download").click()
                        week_download = week_download_info.value
                        week_h5_path = evidence / f"h5-week-{WEEK}.ics"
                        week_download.save_as(str(week_h5_path))
                        if week_download.failure():
                            raise RuntimeError(f"H5 第 {WEEK} 周 ICS 下载失败：{week_download.failure()}")
                        week_h5_payload = week_h5_path.read_bytes()
                        if week_h5_payload != week_response.body():
                            raise RuntimeError(f"H5 第 {WEEK} 周 ICS 与 API 响应不一致。")
                        verify_week_ics(Calendar, week_h5_payload)
                        downloaded_week = parse_ics(Calendar, week_h5_payload, "H5 下载的周 ICS")
                        print(f"H5 实际下载文件：{week_h5_path.name}")
                        for event in sorted(
                            downloaded_week.walk("VEVENT"), key=lambda item: event_start(item)
                        ):
                            print(
                                "  "
                                f"{event.get('SUMMARY')} | "
                                f"{event_start(event):%Y-%m-%d %H:%M}–"
                                f"{event.decoded('DTEND'):%Y-%m-%d %H:%M} | "
                                f"{event.get('LOCATION')}"
                            )
                        if not week_download.suggested_filename.casefold().endswith(".ics"):
                            raise RuntimeError(f"H5 周下载文件名错误：{week_download.suggested_filename}")
                        page.screenshot(path=str(evidence / "h5-class-timetable.png"), full_page=True)
                        if page_errors:
                            raise RuntimeError(f"H5 页面出现 JavaScript 错误：{page_errors}")
                        context.close()
                    except PlaywrightTimeoutError as error:
                        raise RuntimeError(f"H5 课表导出步骤超时：{error}") from error
                    finally:
                        browser.close()

                schedule_after = read_calendar(api_base_url)
                (evidence / "api-calendar-after.json").write_text(
                    json.dumps(schedule_after, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                if schedule_after != schedule_before:
                    raise RuntimeError("导出 ICS 前后，demo-001 的课表 API 数据发生变化。")
                print("demo-001 课表 API 导出前后快照一致；使用仓库应用自带课表入口。")
            finally:
                stop_process(vite_process)
                stop_process(api_process)


def main() -> None:
    evidence = evidence_directory()
    try:
        dependencies = load_dependencies()
        run_smoke(evidence, dependencies)
    except Exception as error:
        for log_name in ("uvicorn.log", "vite.log"):
            log_path = evidence / log_name
            if log_path.exists() and log_path.stat().st_size:
                print(f"\n{log_name}:\n{read_log(log_path)}", file=sys.stderr)
        raise SystemExit(f"真实课表 ICS 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        "真实 demo-001 课表 ICS 冒烟通过：API 学期/第 2 周导出、H5 下载内容、"
        "课程事件、调课停课、时区提醒及导出前后课表数据均符合预期。"
    )


if __name__ == "__main__":
    main()
