"""Exercise study-time slot search through the real H5 interface."""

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
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "smoke-study-time-slots"
STORAGE_KEY = "nebula-class-timetable-v1"
TERM_START = "2026-09-07"
TERM_END = "2026-09-20"
INTERVAL_PATTERN = re.compile(
    r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)\s*(?:-|–|—|~|～|至|到)\s*"
    r"([01]\d|2[0-3]):([0-5]\d)(?!\d)"
)

FIXTURE = {
    "meetings": [
        {
            "id": "overlap-first",
            "course": "重叠课程",
            "weekday": 2,
            "start": "10:15",
            "end": "11:00",
            "room": "测试楼 202",
            "weeks": None,
            "parity": None,
        },
        {
            "id": "touching-middle",
            "course": "相接课程",
            "weekday": 2,
            "start": "10:00",
            "end": "10:30",
            "room": "测试楼 201",
            "weeks": None,
            "parity": None,
        },
        {
            "id": "touching-first",
            "course": "每周课程",
            "weekday": 2,
            "start": "09:00",
            "end": "10:00",
            "room": "测试楼 101",
            "weeks": None,
            "parity": None,
        },
        {
            "id": "odd-week-course",
            "course": "单周课程",
            "weekday": 2,
            "start": "13:00",
            "end": "14:00",
            "room": "测试楼 301",
            "weeks": None,
            "parity": "odd",
        },
        {
            "id": "even-week-course",
            "course": "双周课程",
            "weekday": 2,
            "start": "15:00",
            "end": "16:00",
            "room": "测试楼 302",
            "weeks": None,
            "parity": "even",
        },
    ],
    "options": {
        "termStart": TERM_START,
        "termEnd": TERM_END,
        "teachingWeeks": 2,
        "timeZone": "Asia/Shanghai",
    },
    "exclusions": [],
    "view": "week",
    "week": 1,
}

SCENARIOS = [
    {
        "name": "week-1-merged-and-minimum-90",
        "week": 1,
        "date": "2026-09-08",
        "start": "08:00",
        "end": "18:00",
        "minutes": 90,
        "expected": [("11:00", "13:00"), ("14:00", "18:00")],
    },
    {
        "name": "week-1-minimum-180",
        "week": 1,
        "date": "2026-09-08",
        "start": "08:00",
        "end": "18:00",
        "minutes": 180,
        "expected": [("14:00", "18:00")],
    },
    {
        "name": "week-1-no-free-time-in-merged-block",
        "week": 1,
        "date": "2026-09-08",
        "start": "09:00",
        "end": "11:00",
        "minutes": 1,
        "expected": [],
    },
    {
        "name": "odd-week-course-active",
        "week": 1,
        "date": "2026-09-08",
        "start": "12:00",
        "end": "17:00",
        "minutes": 30,
        "expected": [("12:00", "13:00"), ("14:00", "17:00")],
    },
    {
        "name": "even-week-course-active-after-week-switch",
        "week": 2,
        "date": "2026-09-15",
        "start": "12:00",
        "end": "17:00",
        "minutes": 30,
        "expected": [("12:00", "15:00"), ("16:00", "17:00")],
    },
]


def load_dependencies():
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "Playwright Python 依赖缺失；请先运行 `python -m pip install playwright`。"
            "脚本不会安装 Chromium；请设置 PLAYWRIGHT_BROWSERS_PATH 指向已有浏览器缓存。"
        ) from error
    return PlaywrightError, PlaywrightTimeoutError, sync_playwright


def evidence_directory() -> Path:
    configured = os.environ.get("STUDY_TIME_SLOTS_SMOKE_EVIDENCE_DIR")
    if configured:
        destination = Path(configured).expanduser().resolve()
        destination.mkdir(parents=True, exist_ok=True)
    else:
        destination = Path(tempfile.mkdtemp(prefix="study-time-slots-smoke-"))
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


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def local_storage_value(page) -> str:
    value = page.evaluate("(key) => localStorage.getItem(key)", STORAGE_KEY)
    if not value:
        raise RuntimeError("隔离课表没有写入浏览器 localStorage。")
    return value


def fill_control(page, selector: str, value: str | int) -> None:
    control = page.locator(selector)
    if control.evaluate("element => element.tagName === 'SELECT'"):
        control.select_option(str(value))
    else:
        control.fill(str(value))


def parse_intervals(results) -> list[tuple[str, str]]:
    intervals = []
    for slot_text in results.locator(".ct-study-slot-list li strong").all_inner_texts():
        match = INTERVAL_PATTERN.search(slot_text)
        if match:
            start = f"{match.group(1)}:{match.group(2)}"
            end = f"{match.group(3)}:{match.group(4)}"
            intervals.append((start, end))
    return sorted(set(intervals))


def course_data_snapshot(storage_value: str) -> dict:
    state = json.loads(storage_value)
    return {key: state.get(key) for key in ("meetings", "options", "exclusions")}


def run_scenarios(page, evidence: Path) -> list[dict]:
    records = []
    results = page.locator("#ct-study-results")
    results.wait_for(state="visible", timeout=10_000)
    snapshot_before = local_storage_value(page)
    course_data_before = course_data_snapshot(snapshot_before)
    write_json(evidence / "course-storage-before.json", json.loads(snapshot_before))

    for scenario in SCENARIOS:
        parameters = {
            "date": scenario["date"],
            "start": scenario["start"],
            "end": scenario["end"],
            "min_minutes": scenario["minutes"],
        }
        print(f"查询参数 {scenario['name']}: {json.dumps(parameters, ensure_ascii=False)}")
        previous_text = results.inner_text()
        fill_control(page, "#ct-week", scenario["week"])
        fill_control(page, "#ct-study-date", scenario["date"])
        fill_control(page, "#ct-study-start", scenario["start"])
        fill_control(page, "#ct-study-end", scenario["end"])
        fill_control(page, "#ct-study-minutes", scenario["minutes"])
        page.locator("#ct-study-search").click()
        page.wait_for_timeout(200)
        current_text = results.inner_text()
        if current_text == previous_text:
            page.wait_for_timeout(500)
            current_text = results.inner_text()

        actual = parse_intervals(results)
        storage_after_query = local_storage_value(page)
        course_data_unchanged = course_data_snapshot(storage_after_query) == course_data_before
        record = {
            "name": scenario["name"],
            "parameters": parameters,
            "teaching_week": scenario["week"],
            "expected_intervals": scenario["expected"],
            "actual_intervals": actual,
            "results_text": current_text,
            "course_data_unchanged": course_data_unchanged,
            "saved_teaching_week": json.loads(storage_after_query).get("week"),
        }
        records.append(record)
        write_json(evidence / "results.json", records)
        page.screenshot(path=str(evidence / f"{scenario['name']}.png"), full_page=True)
        print(
            f"预期时段 {scenario['name']}: {scenario['expected']}；"
            f"实际时段: {actual}"
        )

        if actual != scenario["expected"]:
            raise RuntimeError(
                f"{scenario['name']} 返回的空闲时段不符。"
                f"预期：{scenario['expected']}；实际：{actual}；结果文本：{current_text!r}"
            )
        if not scenario["expected"] and "没有达到最短时长的课表空档" not in current_text:
            raise RuntimeError(f"查询 {scenario['name']} 未显示无空档提示：{current_text!r}")
        if not course_data_unchanged:
            raise RuntimeError(f"查询 {scenario['name']} 修改了课程、学期设置或例外日期。")

    snapshot_after = local_storage_value(page)
    write_json(evidence / "course-storage-after.json", json.loads(snapshot_after))
    if course_data_snapshot(snapshot_after) != course_data_before:
        raise RuntimeError("完成所有空闲时段查询后，课程、学期设置或例外日期发生变化。")
    return records


def run_smoke(evidence: Path, dependencies) -> list[dict]:
    PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    npm = require_frontend_prerequisites()
    write_json(evidence / "timetable-fixture.json", FIXTURE)

    api_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    vite_port = available_port()
    while vite_port == api_port:
        vite_port = available_port()
    frontend_url = f"http://127.0.0.1:{vite_port}/?route=class-timetable#student_id={STUDENT_ID}"
    environment = {
        **os.environ,
        "CAMPUS_DB_PATH": str(evidence / "campus.sqlite3"),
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
            [
                sys.executable,
                "-m",
                "uvicorn",
                "server.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
            ],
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
                browser_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "<Playwright 默认缓存>")
                raise RuntimeError(
                    f"现有 Playwright Chromium 不可用（PLAYWRIGHT_BROWSERS_PATH={browser_path}）；"
                    "请配置到已有 Chromium 缓存。脚本不会安装浏览器。"
                ) from error
            try:
                context = browser.new_context(viewport={"width": 1440, "height": 1000})
                fixture_storage = json.dumps(FIXTURE, ensure_ascii=False, separators=(",", ":"))
                storage_key = json.dumps(STORAGE_KEY)
                encoded_fixture = json.dumps(fixture_storage)
                context.add_init_script(
                    f"localStorage.setItem({storage_key}, {encoded_fixture});"
                )
                page = context.new_page()
                page.goto(frontend_url, wait_until="domcontentloaded", timeout=30_000)
                page.locator("#ct-study-date").wait_for(state="visible", timeout=20_000)
                page.locator("#ct-study-results").wait_for(state="visible", timeout=10_000)
                page.screenshot(path=str(evidence / "study-time-slots-initial.png"), full_page=True)
                return run_scenarios(page, evidence)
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
        records = run_smoke(evidence, dependencies)
    except Exception as error:
        for log_name in ("uvicorn.log", "vite.log"):
            log = evidence / log_name
            if log.exists() and log.stat().st_size:
                print(f"\n{log_name}:\n{read_log(log)}", file=sys.stderr)
        raise SystemExit(f"学习空闲时段 UI 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        f"真实 FastAPI + Vite + Playwright 学习空闲时段冒烟通过："
        f"{len(records)} 个查询验证课程周次、合并、时长筛选、空结果、周切换和课程数据不变。"
    )


if __name__ == "__main__":
    main()
