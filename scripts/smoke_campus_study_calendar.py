"""通过真实 H5 界面保存自习计划、下载并解析日历，保留浏览器与服务证据。"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "demo-001"
TIME_ZONE = "Asia/Shanghai"
START_DATE = "2026-12-21"
END_DATE = "2026-12-23"
SMOKE_END_DATE = "2026-12-27"
PLANS = (
    {
        "task": "复习数据素养，整理课堂笔记",
        "date": START_DATE,
        "start": "11:00",
        "end": "12:00",
    },
    {
        "task": "完成算法习题，整理错题",
        "date": END_DATE,
        "start": "16:00",
        "end": "17:30",
    },
    {
        "task": "准备周末读书会材料",
        "date": "2026-12-24",
        "start": "18:00",
        "end": "19:00",
    },
)
LOG = logging.getLogger("campus-study-calendar-smoke")


def evidence_directory() -> Path:
    configured = os.environ.get("CAMPUS_STUDY_CALENDAR_SMOKE_EVIDENCE_DIR")
    if configured:
        destination = Path(configured).expanduser().resolve()
        destination.mkdir(parents=True, exist_ok=True)
        return destination
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).expanduser()
    temporary_root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="campus-study-calendar-smoke-", dir=temporary_root)).resolve()


def configure_logging(evidence: Path) -> None:
    LOG.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(evidence / "smoke.log", mode="w", encoding="utf-8")
    stream_handler = logging.StreamHandler(sys.stdout)
    for handler in (file_handler, stream_handler):
        handler.setFormatter(formatter)
        LOG.addHandler(handler)


def load_dependencies():
    try:
        from icalendar import Calendar
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少冒烟依赖，请先运行 "
            "`python -m pip install -r scripts/requirements-course-calendar-smoke.txt`。"
        ) from error
    return Calendar, PlaywrightError, expect, sync_playwright


def require_frontend_prerequisites() -> str:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("找不到 npm，请先安装 Node.js/npm。")
    if not (WEB_ROOT / "node_modules" / "vite" / "package.json").is_file():
        raise RuntimeError("缺少前端依赖，请先在 web-h5 目录执行 `npm ci`。")
    return npm


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def wait_for_http(process: subprocess.Popen, url: str, log_path: Path, label: str) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label} 服务提前退出，退出码 {process.returncode}。\n{read_log(log_path)}")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    response.read()
                    LOG.info("%s 已就绪 %s", label, url)
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 {label} 超时。\n{read_log(log_path)}")


def stop_process(process: subprocess.Popen | None, label: str) -> None:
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
        process.wait(timeout=5)
    LOG.info("已停止 %s，退出码 %s", label, process.returncode)


def list_api_plans(api_base_url: str) -> list[dict]:
    query = urlencode({"student_id": STUDENT_ID, "start_date": START_DATE, "end_date": SMOKE_END_DATE})
    with urlopen(f"{api_base_url}/api/study-gap-plans?{query}", timeout=10) as response:
        result = json.load(response)
    items = result.get("items")
    if not isinstance(items, list):
        raise RuntimeError(f"自习计划接口返回格式错误 {result}")
    LOG.info("接口原始记录 %s", json.dumps(items, ensure_ascii=False, sort_keys=True))
    return items


def attach_browser_logging(page, failures: list[str]) -> None:
    def on_console(message) -> None:
        LOG.info("浏览器 console.%s %s", message.type, message.text)
        if message.type == "error":
            failures.append(f"console.error {message.text}")

    def on_page_error(error) -> None:
        message = f"pageerror {error}"
        failures.append(message)
        LOG.error(message)

    def on_request_failed(request) -> None:
        message = f"请求失败 {request.method} {request.url} {request.failure}"
        failures.append(message)
        LOG.error(message)

    def on_response(response) -> None:
        if response.status >= 500:
            message = f"HTTP {response.status} {response.url}"
            failures.append(message)
            LOG.error(message)

    page.on("console", on_console)
    page.on("pageerror", on_page_error)
    page.on("requestfailed", on_request_failed)
    page.on("response", on_response)


def screenshot(page, evidence: Path, name: str) -> None:
    path = evidence / name
    page.locator("#planner").screenshot(path=str(path))
    LOG.info("已保存截图 %s", path)


def open_planner(page, frontend_url: str, expect) -> None:
    page.goto(frontend_url, wait_until="networkidle", timeout=30_000)
    page.locator("#student").fill(STUDENT_ID)
    page.locator('[data-tab="planner"]').click()
    expect(page.locator("#study-gap-online")).to_be_visible()
    page.locator("#study-gap-range").select_option("week")
    page.locator("#week-start").fill(START_DATE)
    expect(page.locator("#study-gap-days [data-study-date]")).to_have_count(7)
    expect(page.locator(f'[data-study-date="{START_DATE}"]')).to_contain_text("数据素养")
    expect(page.locator("#study-gap-calendar-timezone")).to_contain_text(TIME_ZONE)
    LOG.info("已通过真实页面打开 %s 当周课表与自习计划", START_DATE)


def save_plan_through_ui(page, plan: dict, expect) -> int:
    day = page.locator(f'[data-study-date="{plan["date"]}"]')
    day.locator("[data-add-free-slot]").last.click()
    form = page.locator("#study-session-form")
    expect(form.locator('[name="date"]')).to_have_value(plan["date"])
    for field in ("task", "date", "start", "end"):
        form.locator(f'[name="{field}"]').fill(plan[field])
    with page.expect_response(
        lambda response: urlparse(response.url).path == "/api/study-gap-plans"
        and response.request.method == "POST",
        timeout=15_000,
    ) as saved_response:
        form.locator("#study-session-submit").click()
    response = saved_response.value
    if response.status != 201:
        raise RuntimeError(f"UI 保存计划失败 HTTP {response.status} {response.text()}")
    result = response.json()
    if result.get("conflicts"):
        raise RuntimeError(f"烟测安排存在意外冲突 {result['conflicts']}")
    plan_id = result["item"]["id"]
    saved_plan = page.locator(f'[data-study-session="{plan_id}"]')
    expect(saved_plan).to_contain_text(plan["task"])
    expect(saved_plan.locator("time")).to_have_text(f'{plan["start"]}–{plan["end"]}')
    expect(page.locator("#study-gap-status")).to_contain_text("计划已保存")
    LOG.info("UI 已保存计划 id=%s %s", plan_id, json.dumps(plan, ensure_ascii=False))
    return plan_id


def validate_calendar(Calendar, path: Path, plan_ids: list[int], plans: tuple[dict, ...]) -> dict:
    try:
        calendar = Calendar.from_ical(path.read_bytes())
    except Exception as error:
        raise RuntimeError(f"下载文件无法解析为 iCalendar {path}") from error
    if str(calendar.get("X-WR-TIMEZONE")) != TIME_ZONE:
        raise RuntimeError("ICS 的 X-WR-TIMEZONE 与浏览器时区不一致。")
    timezones = calendar.walk("VTIMEZONE")
    if len(timezones) != 1 or str(timezones[0].get("TZID")) != TIME_ZONE:
        raise RuntimeError(f"ICS 缺少 {TIME_ZONE} 的 VTIMEZONE 定义。")
    events = calendar.walk("VEVENT")
    if len(events) != len(plans):
        raise RuntimeError(f"ICS 应有 {len(plans)} 个 VEVENT，实际 {len(events)} 个。")
    timezone = ZoneInfo(TIME_ZONE)
    actual = {}
    for event in events:
        uid = str(event.get("UID"))
        if uid in actual:
            raise RuntimeError(f"ICS 存在重复 UID {uid}")
        times = []
        for field in ("DTSTART", "DTEND"):
            value = event.get(field)
            if value is None or value.params.get("TZID") != TIME_ZONE:
                raise RuntimeError(f"ICS {uid} 的 {field} 缺少正确的 TZID。")
            if not isinstance(value.dt, datetime) or value.dt.tzinfo is None:
                raise RuntimeError(f"ICS {uid} 的 {field} 应为带时区的时间。")
            times.append(value.dt.astimezone(timezone).strftime("%Y-%m-%d %H:%M"))
        actual[uid] = (str(event.get("SUMMARY")), *times)
    expected = {
        f"study-gap-plan-{plan_id}@smart-campus-assistant": (
            plan["task"], f'{plan["date"]} {plan["start"]}', f'{plan["date"]} {plan["end"]}',
        )
        for plan_id, plan in zip(plan_ids, plans, strict=True)
    }
    if actual != expected:
        raise RuntimeError(f"ICS 的中文任务、起止时间或 UID 错误。预期 {expected}，实际 {actual}")
    LOG.info("icalendar 解析通过 %s %s", path.name, json.dumps(actual, ensure_ascii=False))
    return actual


def download_calendar(page, evidence: Path, filename: str, expect, plans: tuple[dict, ...]) -> Path:
    page.locator("#study-gap-calendar-start").fill(START_DATE)
    page.locator("#study-gap-calendar-end").fill(END_DATE)
    with page.expect_download(timeout=15_000) as download_info:
        page.locator("#study-gap-calendar-download").click()
    download = download_info.value
    expected_filename = f"study-plans-{START_DATE}-{END_DATE}.ics"
    if download.suggested_filename != expected_filename:
        raise RuntimeError(f"下载文件名错误 {download.suggested_filename}")
    path = evidence / filename
    download.save_as(str(path))
    if download.failure():
        raise RuntimeError(f"浏览器下载失败 {download.failure()}")
    expect(page.locator("#study-gap-calendar-status")).to_contain_text(f"已导出 {len(plans)} 条自习计划")
    expect(page.locator("#study-gap-calendar-status")).to_contain_text(TIME_ZONE)
    LOG.info("浏览器已真实下载 %s，%s 字节", path, path.stat().st_size)
    return path


def verify_empty_range(page, evidence: Path, expect) -> None:
    downloads = []

    def on_download(download) -> None:
        downloads.append(download)

    page.on("download", on_download)
    try:
        page.locator("#study-gap-calendar-start").fill("2026-12-28")
        page.locator("#study-gap-calendar-end").fill("2026-12-29")
        page.locator("#study-gap-calendar-download").click()
        expect(page.locator("#study-gap-calendar-status")).to_contain_text(
            "所选日期范围内没有自习计划，未生成日历文件。"
        )
        page.wait_for_timeout(500)
        if downloads:
            raise RuntimeError("空日期范围产生了日历下载。")
        screenshot(page, evidence, "04-empty-range.png")
        LOG.info("空日期范围显示中文提示，浏览器下载次数为 0")
    finally:
        page.remove_listener("download", on_download)


def run_browser(playwright, dependencies, frontend_url: str, api_base_url: str, evidence: Path) -> None:
    Calendar, PlaywrightError, expect, _ = dependencies
    try:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH") or None,
        )
    except PlaywrightError as error:
        raise RuntimeError(
            "已安装的 Chromium 无法启动，请检查 Playwright 浏览器缓存或设置 "
            "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH 指向现有 Chromium。"
        ) from error
    context = browser.new_context(
        accept_downloads=True, timezone_id=TIME_ZONE, viewport={"width": 1440, "height": 1100},
    )
    page = context.new_page()
    page.set_default_timeout(15_000)
    failures: list[str] = []
    attach_browser_logging(page, failures)
    try:
        LOG.info("已启动真实 Chromium %s，浏览器时区 %s", browser.version, TIME_ZONE)
        if list_api_plans(api_base_url):
            raise RuntimeError("独立烟测数据库中已有自习计划。")
        open_planner(page, frontend_url, expect)
        screenshot(page, evidence, "01-before-save.png")
        plan_ids = [save_plan_through_ui(page, plan, expect) for plan in PLANS]
        expect(page.locator("[data-study-session]")).to_have_count(len(PLANS))
        screenshot(page, evidence, "02-three-plans-saved.png")

        open_planner(page, frontend_url, expect)
        for plan_id, plan in zip(plan_ids, PLANS, strict=True):
            expect(page.locator(f'[data-study-session="{plan_id}"]')).to_contain_text(plan["task"])
        LOG.info("页面重新加载后，两条安排与原始 ID 均保留")
        before_export = list_api_plans(api_base_url)
        if len(before_export) != len(PLANS):
            raise RuntimeError(f"接口应保存 {len(PLANS)} 条自习安排，实际 {len(before_export)} 条。")

        export_plans = PLANS[:2]
        export_ids = plan_ids[:2]
        first_download = download_calendar(page, evidence, "study-plans.ics", expect, export_plans)
        first_events = validate_calendar(Calendar, first_download, export_ids, export_plans)
        screenshot(page, evidence, "03-calendar-downloaded.png")
        repeated_download = download_calendar(page, evidence, "study-plans-repeat.ics", expect, export_plans)
        if validate_calendar(Calendar, repeated_download, export_ids, export_plans) != first_events:
            raise RuntimeError("重复导出的事件或稳定 UID 发生变化。")
        if any(f"study-gap-plan-{plan_id}@smart-campus-assistant" in first_events for plan_id in plan_ids[2:]):
            raise RuntimeError("导出范围外的自习安排出现在 ICS 中。")
        verify_empty_range(page, evidence, expect)
        if list_api_plans(api_base_url) != before_export:
            raise RuntimeError("导出操作改变了接口中的原始自习计划记录。")
        LOG.info("两次下载与空范围导出后，接口原始记录完全相同")
        if failures:
            raise RuntimeError("浏览器出现错误\n" + "\n".join(failures))
        LOG.info("console.error、pageerror、请求失败及 HTTP 5xx 监听均无错误")
    except Exception:
        try:
            page.screenshot(path=str(evidence / "failure.png"), full_page=True)
        except Exception as error:
            LOG.error("失败现场截图保存失败 %s", error)
        raise
    finally:
        context.close()
        browser.close()


def run_smoke(evidence: Path, dependencies) -> None:
    npm = require_frontend_prerequisites()
    api_port = available_port()
    vite_port = available_port()
    while vite_port == api_port:
        vite_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    frontend_origin = f"http://127.0.0.1:{vite_port}"
    frontend_url = f"{frontend_origin}/#student_id={STUDENT_ID}"
    api_log_path = evidence / "uvicorn.log"
    vite_log_path = evidence / "vite.log"
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir())).expanduser()
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="campus-study-calendar-db-", dir=temporary_root) as database_dir:
        database_path = Path(database_dir).resolve() / "campus.sqlite3"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "CAMPUS_CORS_ORIGINS": frontend_origin,
            "OPENAI_API_KEY": "",
            "VITE_API_BASE_URL": api_base_url,
        }
        LOG.info("独立数据库 %s", database_path)
        with api_log_path.open("w", encoding="utf-8") as api_log, vite_log_path.open("w", encoding="utf-8") as vite_log:
            api_process = None
            vite_process = None
            try:
                api_process = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                    cwd=ROOT, env=environment, stdout=api_log, stderr=subprocess.STDOUT,
                    start_new_session=os.name == "posix",
                )
                wait_for_http(api_process, f"{api_base_url}/api/health", api_log_path, "FastAPI")
                vite_process = subprocess.Popen(
                    [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(vite_port), "--strictPort"],
                    cwd=WEB_ROOT, env=environment, stdout=vite_log, stderr=subprocess.STDOUT,
                    start_new_session=os.name == "posix",
                )
                wait_for_http(vite_process, frontend_origin, vite_log_path, "Vite")
                with dependencies[3]() as playwright:
                    run_browser(playwright, dependencies, frontend_url, api_base_url, evidence)
            finally:
                stop_process(vite_process, "Vite")
                stop_process(api_process, "FastAPI")
        LOG.info("已清理烟测服务，将删除独立数据库目录 %s", database_dir)


def main() -> int:
    evidence = evidence_directory()
    configure_logging(evidence)
    LOG.info("冒烟证据目录 %s", evidence)
    try:
        run_smoke(evidence, load_dependencies())
    except Exception:
        LOG.exception("自习计划日历真实浏览器冒烟失败")
        for name in ("uvicorn.log", "vite.log"):
            log = read_log(evidence / name)
            if log:
                LOG.error("%s\n%s", name, log)
        LOG.error("证据目录 %s", evidence)
        return 1
    LOG.info("真实浏览器冒烟通过，涵盖三条 UI 保存、日期范围筛选、重载持久化、ICS 解析与稳定 UID、空范围提示及原记录一致性")
    LOG.info("截图、两个 ICS 文件及执行/API/Vite 日志保存在 %s", evidence)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
