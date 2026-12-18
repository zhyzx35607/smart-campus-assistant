"""Exercise local timetable ICS export through the real H5 interface."""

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
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "smoke-timetable-ics"
TERM_START = "2026-09-07"
TERM_END = "2026-09-20"
TEACHING_WEEKS = 3
TIME_ZONE = "Asia/Shanghai"
STORAGE_KEY = "nebula-class-timetable-v1"

EXPECTED_EVENTS = {
    1: {
        "每周课程": ("2026-09-07", "09:00", "10:30", "星轨教学楼 A101"),
        "单周课程": ("2026-09-08", "11:00", "12:00", "星轨教学楼 A102"),
    },
    2: {
        "每周课程": ("2026-09-14", "09:00", "10:30", "星轨教学楼 A101"),
        "双周课程": ("2026-09-16", "13:00", "14:00", "晨光教学楼 B202"),
        "指定周课程": ("2026-09-17", "15:00", "16:00", "晨光教学楼 B203"),
    },
}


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


def read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def write_fixture(path: Path) -> None:
    rows = [
        ("course", "weekday", "start", "end", "room", "weeks"),
        ("每周课程", "1", "09:00", "10:30", "星轨教学楼 A101", "每周"),
        ("单周课程", "2", "11:00", "12:00", "星轨教学楼 A102", "单周"),
        ("双周课程", "3", "13:00", "14:00", "晨光教学楼 B202", "双周"),
        ("指定周课程", "4", "15:00", "16:00", "晨光教学楼 B203", "2"),
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fixture:
        csv.writer(fixture, lineterminator="\n").writerows(rows)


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


def local_storage_value(page) -> str:
    value = page.evaluate("(key) => localStorage.getItem(key)", STORAGE_KEY)
    if not value:
        raise RuntimeError("UI 导入后没有在浏览器 localStorage 保存课表。")
    return value


def screenshot_timetable(page, evidence: Path, filename: str) -> None:
    page.locator("#class-calendar").screenshot(path=str(evidence / filename))


def prepare_timetable(page, frontend_url: str, fixture: Path, evidence: Path, screenshot: str) -> None:
    page.goto(frontend_url, wait_until="domcontentloaded", timeout=30_000)
    page.locator("#ct-file").wait_for(state="visible", timeout=20_000)

    options = page.locator("#ct-options")
    options.locator('[name="termStart"]').fill(TERM_START)
    options.locator('[name="termEnd"]').fill(TERM_END)
    options.locator('[name="teachingWeeks"]').fill(str(TEACHING_WEEKS))
    options.locator('[name="timeZone"]').select_option(TIME_ZONE)
    options.locator('button[type="submit"]').click()
    page.locator("#ct-import-status").get_by_text("学期设置已保存").wait_for(timeout=5_000)

    page.locator("#ct-file").set_input_files(str(fixture))
    page.locator("#ct-mapping-area").wait_for(state="visible", timeout=5_000)
    page.locator("#ct-import").click()
    page.locator("#ct-import-status").get_by_text("已导入 4 门课程").wait_for(timeout=5_000)
    page.locator("#ct-calendar .ct-event").first.wait_for(state="visible", timeout=5_000)
    screenshot_timetable(page, evidence, screenshot)


def check_download(Calendar, downloaded_path: Path, selected_week: int) -> None:
    try:
        calendar = Calendar.from_ical(downloaded_path.read_bytes())
    except Exception as error:
        raise RuntimeError(f"下载文件不是可解析的 iCalendar：{downloaded_path.name}") from error

    if str(calendar.get("X-WR-TIMEZONE")) != TIME_ZONE:
        raise RuntimeError("ICS 的 X-WR-TIMEZONE 不是 Asia/Shanghai。")
    timezones = calendar.walk("VTIMEZONE")
    if len(timezones) != 1 or str(timezones[0].get("TZID")) != TIME_ZONE:
        raise RuntimeError("ICS 缺少正确的 Asia/Shanghai VTIMEZONE 定义。")

    events = calendar.walk("VEVENT")
    expected = EXPECTED_EVENTS[selected_week]
    actual_by_title = {}
    timezone = ZoneInfo(TIME_ZONE)
    for event in events:
        title = str(event.get("SUMMARY"))
        if title in actual_by_title:
            raise RuntimeError(f"ICS 中出现重复课程事件：{title}")
        start_property = event.get("DTSTART")
        end_property = event.get("DTEND")
        if start_property.params.get("TZID") != TIME_ZONE or end_property.params.get("TZID") != TIME_ZONE:
            raise RuntimeError(f"ICS 事件未使用 {TIME_ZONE} 时区：{title}")
        start = start_property.dt
        end = end_property.dt
        if start.tzinfo is None or end.tzinfo is None:
            raise RuntimeError(f"ICS 事件缺少明确时区：{title}")
        actual_by_title[title] = (
            start.astimezone(timezone).strftime("%Y-%m-%d"),
            start.astimezone(timezone).strftime("%H:%M"),
            end.astimezone(timezone).strftime("%H:%M"),
            str(event.get("LOCATION", "")),
        )

    if actual_by_title != expected:
        raise RuntimeError(
            f"第 {selected_week} 周 ICS 事件不符合预期。\n"
            f"预期：{expected}\n实际：{actual_by_title}"
        )


def export_week(page, evidence: Path, week: int, Calendar) -> None:
    page.locator("#ct-week").select_option(str(week))
    expected = EXPECTED_EVENTS[week]
    visible_events = page.locator("#ct-calendar .ct-event")
    if visible_events.count() != len(expected):
        raise RuntimeError(f"UI 第 {week} 周显示的课程数量不正确。")
    storage_before = local_storage_value(page)

    try:
        with page.expect_download(timeout=15_000) as download_info:
            page.locator("#ct-local-export").click()
    except Exception as error:
        raise RuntimeError(f"第 {week} 周点击导出后没有下载 ICS 文件。") from error
    download = download_info.value
    if not download.suggested_filename.casefold().endswith(".ics"):
        raise RuntimeError(f"浏览器下载文件扩展名错误：{download.suggested_filename}")
    downloaded_path = evidence / f"week-{week}.ics"
    download.save_as(str(downloaded_path))
    if download.failure():
        raise RuntimeError(f"浏览器下载失败：{download.failure()}")

    status = page.locator("#ct-local-export-status")
    status.get_by_text(f"已下载 {len(expected)} 个本地课程事件，时区为 {TIME_ZONE}。").wait_for(timeout=5_000)
    storage_after = local_storage_value(page)
    if storage_after != storage_before:
        raise RuntimeError(f"导出第 {week} 周课表时 localStorage 内容发生变化。")
    check_download(Calendar, downloaded_path, week)
    screenshot_timetable(page, evidence, f"week-{week}-exported.png")


def verify_empty_week(browser, frontend_url: str, fixture: Path, evidence: Path) -> None:
    context = browser.new_context(accept_downloads=True)
    page = context.new_page()
    downloads = []
    page.on("download", downloads.append)
    try:
        prepare_timetable(page, frontend_url, fixture, evidence, "empty-week-imported.png")
        page.locator("#ct-week").select_option("3")
        if page.locator("#ct-calendar .ct-event").count() != 0:
            raise RuntimeError("第 3 周应没有课程，但 UI 显示了课程。")
        storage_before = local_storage_value(page)
        page.locator("#ct-local-export").click()
        error_status = page.locator("#ct-local-export-status .ct-error")
        error_status.get_by_text("当前没有可导出的课程日期").wait_for(timeout=5_000)
        page.wait_for_timeout(500)
        if downloads:
            raise RuntimeError("空课表周错误提示后不应产生 ICS 下载。")
        if local_storage_value(page) != storage_before:
            raise RuntimeError("空课表周导出失败时 localStorage 内容发生变化。")
        screenshot_timetable(page, evidence, "week-3-empty-error.png")
    finally:
        context.close()


def run_smoke(evidence: Path, dependencies) -> None:
    Calendar, PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    npm = require_frontend_prerequisites()
    fixture = evidence / "timetable-fixture.csv"
    write_fixture(fixture)

    api_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    vite_port = available_port()
    while vite_port == api_port:
        vite_port = available_port()
    frontend_url = f"http://127.0.0.1:{vite_port}/?route=class-timetable#student_id={STUDENT_ID}"
    database_path = evidence / "campus.sqlite3"
    environment = {
        **os.environ,
        "CAMPUS_DB_PATH": str(database_path),
        "CAMPUS_CORS_ORIGINS": f"http://127.0.0.1:{vite_port}",
        "OPENAI_API_KEY": "",
        "VITE_API_BASE_URL": api_base_url,
    }
    api_log_path = evidence / "uvicorn.log"
    vite_log_path = evidence / "vite.log"
    api_log = api_log_path.open("w", encoding="utf-8")
    vite_log = vite_log_path.open("w", encoding="utf-8")
    api_process = None
    vite_process = None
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
            [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(vite_port), "--strictPort"],
            cwd=WEB_ROOT,
            env=environment,
            stdout=vite_log,
            stderr=subprocess.STDOUT,
            start_new_session=os.name == "posix",
        )
        wait_for_http(vite_process, f"http://127.0.0.1:{vite_port}/", vite_log_path, "Vite")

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
                prepare_timetable(page, frontend_url, fixture, evidence, "after-ui-import.png")
                export_week(page, evidence, 1, Calendar)
                export_week(page, evidence, 2, Calendar)
                context.close()
                verify_empty_week(browser, frontend_url, fixture, evidence)
            except PlaywrightTimeoutError as error:
                raise RuntimeError(f"浏览器 UI 冒烟步骤超时：{error}") from error
            finally:
                browser.close()
    finally:
        stop_process(vite_process)
        stop_process(api_process)
        vite_log.close()
        api_log.close()


def main() -> None:
    evidence = evidence_directory()
    try:
        dependencies = load_dependencies()
        run_smoke(evidence, dependencies)
    except Exception as error:
        for log_name in ("uvicorn.log", "vite.log"):
            log = evidence / log_name
            if log.exists() and log.stat().st_size:
                print(f"\n{log_name}:\n{read_log(log)}", file=sys.stderr)
        raise SystemExit(f"课表 ICS UI 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        "真实 H5 课表 ICS 冒烟通过：CSV UI 导入、每周/单周/双周/指定周映射、"
        "第 1/2 周下载解析、空周错误提示、时区及导出前后 localStorage 均符合预期。"
    )


if __name__ == "__main__":
    main()
