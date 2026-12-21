"""通过真实 H5 界面验证本地整学期课表日历导出。"""

from __future__ import annotations

import csv
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
FIXTURE = ROOT / "examples" / "timetable_calendar" / "local-semester.csv"
TERM_START = "2026-09-07"
TERM_END = "2026-12-18"
TEACHING_WEEKS = 16
TIME_ZONE = "Asia/Shanghai"
STORAGE_KEY = "nebula-class-timetable-v1"
EXPECTED_EVENT_COUNT = 58
EXPECTED_DATE_RANGE = ("2026-09-07", "2026-12-17")
WEEKDAYS = {"周一": 1, "周二": 2, "周三": 3, "周四": 4, "周五": 5, "周六": 6, "周日": 7}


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
            "缺少 Python 依赖 Playwright；请先运行 `python -m pip install -r scripts/requirements-course-calendar-smoke.txt`。"
        ) from error

    return Calendar, PlaywrightError, PlaywrightTimeoutError, sync_playwright


def evidence_directory() -> Path:
    configured = os.environ.get("TIMETABLE_CALENDAR_SMOKE_EVIDENCE_DIR")
    if configured:
        destination = Path(configured).expanduser().resolve()
    else:
        destination = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).expanduser() / "timetable-calendar-smoke"
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    print(f"冒烟证据目录：{destination}")
    return destination


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def require_frontend_prerequisites() -> str:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("找不到 npm；请安装 Node.js/npm 后再运行该冒烟脚本。")
    vite_entry = WEB_ROOT / "node_modules" / "vite" / "package.json"
    if not vite_entry.is_file():
        raise RuntimeError(
            "找不到 web-h5 的 Vite 依赖；请先在 `web-h5` 目录运行 `npm ci`。"
            "冒烟脚本不会自动安装前端依赖。"
        )
    return npm


def read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def wait_for_http(process: subprocess.Popen, url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Vite 服务提前退出：\n{read_log(log_path)}")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    response.read()
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 Vite 服务超时：\n{read_log(log_path)}")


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


def expected_events_from_fixture(fixture: Path) -> Counter:
    events = Counter()
    first_monday = date.fromisoformat(TERM_START)
    last_day = date.fromisoformat(TERM_END)
    with fixture.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            weekday = WEEKDAYS[row["星期"]]
            selection = row["教学周"]
            if selection == "每周":
                weeks = range(1, TEACHING_WEEKS + 1)
            elif selection == "单周":
                weeks = (week for week in range(1, TEACHING_WEEKS + 1) if week % 2 == 1)
            elif selection == "双周":
                weeks = (week for week in range(1, TEACHING_WEEKS + 1) if week % 2 == 0)
            else:
                selected = set()
                for part in selection.split(","):
                    bounds = [int(value) for value in part.split("-")]
                    selected.update(range(bounds[0], bounds[-1] + 1))
                weeks = sorted(selected)

            for week in weeks:
                event_date = first_monday + timedelta(days=(week - 1) * 7 + weekday - 1)
                if event_date < first_monday or event_date > last_day:
                    continue
                events[(row["课程"], event_date.isoformat(), row["开始时间"], row["结束时间"], row["教室"])] += 1
    return events


def check_download(Calendar, downloaded_path: Path, expected: Counter) -> None:
    try:
        calendar = Calendar.from_ical(downloaded_path.read_bytes())
    except Exception as error:
        raise RuntimeError(f"下载文件不是可解析的 iCalendar：{downloaded_path.name}") from error

    if str(calendar.get("X-WR-TIMEZONE")) != TIME_ZONE:
        raise RuntimeError(f"ICS 的 X-WR-TIMEZONE 不是 {TIME_ZONE}。")
    timezones = calendar.walk("VTIMEZONE")
    if len(timezones) != 1 or str(timezones[0].get("TZID")) != TIME_ZONE:
        raise RuntimeError(f"ICS 缺少正确的 {TIME_ZONE} VTIMEZONE 定义。")
    if calendar.walk("VALARM"):
        raise RuntimeError("本地课表 ICS 不应包含自动提醒。")

    actual = Counter()
    timezone = ZoneInfo(TIME_ZONE)
    for event in calendar.walk("VEVENT"):
        title = str(event.get("SUMMARY", ""))
        start_property = event.get("DTSTART")
        end_property = event.get("DTEND")
        if start_property is None or end_property is None:
            raise RuntimeError(f"ICS 课程事件缺少开始或结束时间：{title}")
        if start_property.params.get("TZID") != TIME_ZONE or end_property.params.get("TZID") != TIME_ZONE:
            raise RuntimeError(f"ICS 课程事件未使用 {TIME_ZONE} 时区：{title}")
        start = start_property.dt
        end = end_property.dt
        if start.tzinfo is None or end.tzinfo is None:
            raise RuntimeError(f"ICS 课程事件缺少明确时区：{title}")
        local_start = start.astimezone(timezone)
        local_end = end.astimezone(timezone)
        if local_start.date() != local_end.date():
            raise RuntimeError(f"ICS 课程事件跨越日期：{title}")
        actual[(
            title,
            local_start.strftime("%Y-%m-%d"),
            local_start.strftime("%H:%M"),
            local_end.strftime("%H:%M"),
            str(event.get("LOCATION", "")),
        )] += 1

    if actual != expected:
        missing = expected - actual
        unexpected = actual - expected
        raise RuntimeError(f"ICS 事件与 CSV 展开结果不符。缺少：{dict(missing)}；多出：{dict(unexpected)}")


def local_storage_value(page) -> str:
    value = page.evaluate("(key) => localStorage.getItem(key)", STORAGE_KEY)
    if not value:
        raise RuntimeError("UI 导入后没有在浏览器 localStorage 保存课表。")
    return value


def run_smoke(evidence: Path, dependencies) -> None:
    Calendar, PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    if not FIXTURE.is_file():
        raise RuntimeError(f"找不到本地学期课表示例：{FIXTURE}")
    fixture_before = FIXTURE.read_bytes()
    expected = expected_events_from_fixture(FIXTURE)
    if len(expected) != EXPECTED_EVENT_COUNT:
        raise RuntimeError(f"fixture 应展开为 {EXPECTED_EVENT_COUNT} 个事件，实际为 {len(expected)} 个。")
    event_dates = sorted(event[1] for event in expected)
    actual_range = (event_dates[0], event_dates[-1])
    if actual_range != EXPECTED_DATE_RANGE:
        raise RuntimeError(f"fixture 事件日期范围不符合预期：{actual_range}")

    npm = require_frontend_prerequisites()
    port = available_port()
    frontend_url = f"http://127.0.0.1:{port}/?route=class-timetable"
    log_path = evidence / "vite.log"
    with log_path.open("w", encoding="utf-8") as vite_log:
        vite_process = subprocess.Popen(
            [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
            cwd=WEB_ROOT,
            env=os.environ.copy(),
            stdout=vite_log,
            stderr=subprocess.STDOUT,
            start_new_session=os.name == "posix",
        )
        try:
            wait_for_http(vite_process, f"http://127.0.0.1:{port}/", log_path)
            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(
                        headless=True,
                        executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH") or None,
                    )
                except PlaywrightError as error:
                    raise RuntimeError(
                        "Playwright Chromium 不可用；请确认已安装 Chromium，并在需要时设置 PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH。"
                    ) from error
                try:
                    context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
                    page = context.new_page()
                    page.goto(frontend_url, wait_until="domcontentloaded", timeout=30_000)
                    page.locator("#ct-file").wait_for(state="visible", timeout=20_000)
                    page.locator('#ct-options [name="termStart"]').fill(TERM_START)
                    page.locator('#ct-options [name="termEnd"]').fill(TERM_END)
                    page.locator('#ct-options [name="teachingWeeks"]').fill(str(TEACHING_WEEKS))
                    page.locator('#ct-options [name="timeZone"]').select_option(TIME_ZONE)
                    page.locator('#ct-options button[type="submit"]').click()
                    page.locator("#ct-import-status").get_by_text("学期设置已保存").wait_for(timeout=5_000)
                    page.locator("#ct-file").set_input_files(str(FIXTURE))
                    page.locator("#ct-mapping-area").wait_for(state="visible", timeout=5_000)
                    page.locator("#ct-import").click()
                    page.locator("#ct-import-status").get_by_text("已导入 5 门课程并保存到此浏览器").wait_for(timeout=5_000)

                    summary = page.locator("#ct-local-export-summary")
                    summary.get_by_text("5 门课程").wait_for(timeout=5_000)
                    expected_summary = (
                        f"5 门课程 · {EXPECTED_EVENT_COUNT} 个实际课程事件 · "
                        f"实际日期范围：{EXPECTED_DATE_RANGE[0]} 至 {EXPECTED_DATE_RANGE[1]}"
                    )
                    if expected_summary not in summary.inner_text():
                        raise RuntimeError(f"导出前 UI 摘要不符合预期：{summary.inner_text()}")

                    storage_before = local_storage_value(page)
                    download_path = evidence / "local-semester.ics"
                    try:
                        with page.expect_download(timeout=15_000) as download_info:
                            page.locator("#ct-local-export").click()
                    except Exception as error:
                        raise RuntimeError("点击本地导出后没有下载 ICS 文件。") from error
                    download = download_info.value
                    expected_filename = f"class-timetable-{TERM_START}-{TERM_END}.ics"
                    if download.suggested_filename != expected_filename:
                        raise RuntimeError(f"导出文件名不符合预期：{download.suggested_filename}")
                    download.save_as(str(download_path))
                    if download.failure():
                        raise RuntimeError(f"浏览器下载失败：{download.failure()}")
                    page.locator("#ct-local-export-status").get_by_text(
                        f"已下载 {EXPECTED_EVENT_COUNT} 个本地课程事件，时区为 {TIME_ZONE}。"
                    ).wait_for(timeout=5_000)
                    if local_storage_value(page) != storage_before:
                        raise RuntimeError("导出课表时 localStorage 内容发生变化。")
                    check_download(Calendar, download_path, expected)
                    if FIXTURE.read_bytes() != fixture_before:
                        raise RuntimeError("执行冒烟时原始 CSV fixture 内容发生变化。")
                    context.close()
                except PlaywrightTimeoutError as error:
                    raise RuntimeError(f"浏览器 UI 冒烟步骤超时：{error}") from error
                finally:
                    browser.close()
        finally:
            stop_process(vite_process)


def main() -> None:
    evidence = evidence_directory()
    try:
        dependencies = load_dependencies()
        run_smoke(evidence, dependencies)
    except Exception as error:
        log = evidence / "vite.log"
        if log.exists() and log.stat().st_size:
            print(f"\nvite.log:\n{read_log(log)}", file=sys.stderr)
        raise SystemExit(f"本地课表日历导出 UI 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        f"真实 H5 本地课表日历导出冒烟通过：5 门课程、{EXPECTED_EVENT_COUNT} 个事件、"
        f"{TIME_ZONE} 时区及导出前后 localStorage 均符合预期。"
    )
    print(f"ICS 文件：{evidence / 'local-semester.ics'}")


if __name__ == "__main__":
    main()
