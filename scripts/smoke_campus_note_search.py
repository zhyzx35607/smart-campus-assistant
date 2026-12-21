"""Exercise course-note search, scoping, and first-hit navigation in the real H5 app."""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "demo-001"
DATA_COURSE = "数据素养"
OTHER_COURSE = "星图设计"
TITLE_TERM = "星尘甲"
BODY_TERM = "月桂叶"
BODY_CONTENT = "先检查温度计读数；再记录月桂叶样本；最后复核月桂叶样本与原表。"

FIXTURES = (
    {
        "course": DATA_COURSE,
        "title": "标题命中记录：星尘甲",
        "date": "2026-12-15",
        "content": "正文内容记录：数据清洗流程已完成。",
    },
    {
        "course": DATA_COURSE,
        "title": "课堂复盘：实验记录",
        "date": "2026-12-16",
        "content": BODY_CONTENT,
    },
    {
        "course": OTHER_COURSE,
        "title": "星图课程复盘",
        "date": "2026-12-17",
        "content": "今日观察也提到月桂叶，随后完成草图。",
    },
)


def load_dependencies():
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Python 依赖 Playwright；请先运行 `python -m pip install playwright`，"
            "并设置 `PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright` 复用预装 Chromium。"
        ) from error
    return PlaywrightError, PlaywrightTimeoutError, sync_playwright


def evidence_directory() -> Path:
    root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    root.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix="campus-note-search-smoke-", dir=root))
    (destination / "screenshots").mkdir()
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
    if not (WEB_ROOT / "node_modules" / "vite" / "package.json").is_file():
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


def post_json(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            result = json.load(response)
            if response.status != 201:
                raise RuntimeError(f"创建笔记返回 HTTP {response.status}: {result}")
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"创建笔记失败，HTTP {error.code}: {detail}") from error
    if not isinstance(result, dict):
        raise TypeError("课程笔记 API 未返回 JSON 对象。")
    return result


def get_json(url: str) -> dict:
    with urlopen(url, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}: {url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"API 未返回 JSON 对象: {url}")
    return result


def attach_browser_error_monitors(page):
    errors = {"console": [], "page": [], "request": [], "response": []}

    def on_console(message) -> None:
        if message.type == "error":
            errors["console"].append(message.text)

    def on_page_error(error) -> None:
        errors["page"].append(str(error))

    def on_request_failed(request) -> None:
        failure = request.failure
        reason = getattr(failure, "error_text", None) if failure else None
        suffix = f" ({reason})" if reason else ""
        errors["request"].append(f"{request.method} {request.url}{suffix}")

    def on_response(response) -> None:
        if response.status >= 400:
            errors["response"].append(f"{response.status} {response.request.method} {response.url}")

    page.on("console", on_console)
    page.on("pageerror", on_page_error)
    page.on("requestfailed", on_request_failed)
    page.on("response", on_response)
    return errors


def assert_no_browser_errors(errors: dict[str, list[str]]) -> None:
    failures = [f"{name}:\n  " + "\n  ".join(messages) for name, messages in errors.items() if messages]
    if failures:
        raise RuntimeError("浏览器运行期间出现错误：\n" + "\n".join(failures))


def screenshot(page, evidence: Path, name: str) -> None:
    page.screenshot(path=str(evidence / "screenshots" / f"{name}.png"), full_page=True)


def note_cards(page):
    return page.locator("#course-notes-list [data-course-note]")


def search_response_predicate(keyword: str, course: str | None = None):
    def is_search(response) -> bool:
        url = response.url
        if response.request.method != "GET":
            return False
        try:
            from urllib.parse import parse_qs, urlparse

            parsed = urlparse(url)
            query = parse_qs(parsed.query)
        except ValueError:
            return False
        return (
            parsed.path == "/api/course-notes"
            and query.get("keyword", [""])[0] == keyword
            and query.get("course", [""])[0] == (course or "")
        )

    return is_search


def search(page, keyword: str, course: str | None = None) -> None:
    field = page.locator("#course-notes-keyword")
    if keyword:
        field.fill(keyword)
        action = page.get_by_role("button", name="搜索", exact=True)
    else:
        course = course if course is not None else page.locator("#course-notes-course").input_value()
        action = page.get_by_role("button", name="清除关键词", exact=True)
    with page.expect_response(search_response_predicate(keyword, course), timeout=15_000) as response_info:
        action.click()
    response = response_info.value
    if not response.ok:
        raise RuntimeError(f"关键词 {keyword!r} 搜索 API 返回 HTTP {response.status}。")


def select_course(page, course: str) -> None:
    selector = page.locator("#course-notes-course")
    keyword = page.locator("#course-notes-keyword").input_value().strip()
    try:
        with page.expect_response(search_response_predicate(keyword, course), timeout=15_000) as response_info:
            selector.select_option(label=course, timeout=15_000)
    except Exception as error:
        options = selector.locator("option").all_text_contents()
        raise RuntimeError(f"课程下拉框中找不到 {course!r}；当前选项：{options}") from error
    response = response_info.value
    if not response.ok:
        raise RuntimeError(f"课程 {course!r} 筛选 API 返回 HTTP {response.status}。")


def run_ui_flow(
    page, frontend_url: str, api_base_url: str, evidence: Path, expected_ids: dict[str, int]
) -> None:
    page.goto(frontend_url, wait_until="networkidle")
    results = page.locator("#course-notes-list")
    results.wait_for(state="visible")
    page.wait_for_function(
        "course => Array.from(document.querySelectorAll('#course-notes-course option'))"
        ".some(option => option.textContent.trim() === course)",
        arg=DATA_COURSE,
        timeout=15_000,
    )
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 3",
        timeout=15_000,
    )
    screenshot(page, evidence, "01-initial-results")

    search(page, TITLE_TERM)
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 1",
        timeout=15_000,
    )
    title_card = note_cards(page).first
    if str(expected_ids["title"]) != title_card.get_attribute("data-course-note"):
        raise RuntimeError("标题关键词没有返回对应的精确笔记。")
    if title_card.locator("h3").inner_text() != FIXTURES[0]["title"]:
        raise RuntimeError("标题关键词命中笔记标题不符。")
    screenshot(page, evidence, "02-title-hit")

    search(page, "不存在的课程笔记词")
    page.locator("#course-notes-list .course-notes-empty").wait_for(state="visible", timeout=10_000)
    if note_cards(page).count() != 0:
        raise RuntimeError("无匹配关键词仍显示了课程笔记。")
    screenshot(page, evidence, "03-no-match")

    search(page, "")
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 3",
        timeout=15_000,
    )
    screenshot(page, evidence, "04-cleared-restored")

    search(page, BODY_TERM)
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 2",
        timeout=15_000,
    )
    body_ids = {int(value) for value in note_cards(page).evaluate_all("cards => cards.map(card => card.dataset.courseNote)")}
    expected_body_ids = {expected_ids["body"], expected_ids["other"]}
    if body_ids != expected_body_ids:
        raise RuntimeError(f"正文关键词搜索结果不符：实际 {body_ids}，预期 {expected_body_ids}。")
    screenshot(page, evidence, "05-body-hits-all-courses")

    select_course(page, DATA_COURSE)
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 1",
        timeout=15_000,
    )
    if note_cards(page).first.get_attribute("data-course-note") != str(expected_ids["body"]):
        raise RuntimeError("课程筛选未将正文搜索结果限定到数据素养笔记。")
    screenshot(page, evidence, "06-body-hit-data-course")

    select_course(page, OTHER_COURSE)
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 1",
        timeout=15_000,
    )
    if note_cards(page).first.get_attribute("data-course-note") != str(expected_ids["other"]):
        raise RuntimeError("课程筛选未将正文搜索结果限定到星图设计笔记。")
    screenshot(page, evidence, "07-body-hit-other-course")

    select_course(page, DATA_COURSE)
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 1",
        timeout=15_000,
    )
    with page.expect_response(
        lambda response: response.request.method == "GET"
        and response.url.split("?")[0].endswith(f"/api/course-notes/{expected_ids['body']}"),
        timeout=15_000,
    ) as detail_response_info:
        note_cards(page).get_by_role("button", name="查看笔记", exact=True).click()
    detail_response = detail_response_info.value
    if not detail_response.ok:
        raise RuntimeError(f"打开命中笔记 API 返回 HTTP {detail_response.status}。")
    detail = page.locator("#course-notes-detail [data-note-detail]")
    detail.wait_for(state="visible", timeout=15_000)
    if detail.get_attribute("data-note-detail") != str(expected_ids["body"]):
        raise RuntimeError("点击搜索结果后打开了错误的课程笔记。")
    content = detail.locator(".course-note-content")
    if content.inner_text() != BODY_CONTENT:
        raise RuntimeError("打开笔记后正文内容被改写或截断。")
    marks = content.locator("mark")
    if marks.count() != 2 or marks.nth(0).inner_text() != BODY_TERM:
        raise RuntimeError(
            f"详情没有定位正文中的首个搜索命中；高亮文本为 {marks.all_inner_texts()}。"
        )
    first_match = content.locator("[data-note-match]").first
    if not first_match.evaluate("target => target === document.activeElement"):
        raise RuntimeError("打开笔记后首个正文命中没有获得焦点。")
    match_bounds = first_match.evaluate(
        "target => { const bounds = target.getBoundingClientRect(); "
        "return { top: bounds.top, height: bounds.height, viewportHeight: window.innerHeight }; }"
    )
    if match_bounds["top"] < 0 or match_bounds["top"] + match_bounds["height"] > match_bounds["viewportHeight"]:
        raise RuntimeError(f"打开笔记后首个正文命中未定位到可视区域：{match_bounds}。")
    screenshot(page, evidence, "08-opened-first-body-hit")

    detail_data = get_json(
        f"{api_base_url}/api/course-notes/{expected_ids['body']}?{urlencode({'student_id': STUDENT_ID})}"
    ).get("item")
    if not isinstance(detail_data, dict) or detail_data.get("content") != BODY_CONTENT:
        raise RuntimeError(f"服务端笔记正文发生改变：{detail_data}")

    page.get_by_role("button", name="返回搜索结果", exact=True).click()
    page.wait_for_function(
        "() => document.querySelectorAll('#course-notes-list [data-course-note]').length === 1",
        timeout=10_000,
    )
    if note_cards(page).first.get_attribute("data-course-note") != str(expected_ids["body"]):
        raise RuntimeError("从详情返回后没有恢复原搜索及课程筛选结果。")
    screenshot(page, evidence, "09-returned-to-filtered-results")


def run_smoke(evidence: Path, dependencies) -> None:
    PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    npm = require_frontend_prerequisites()
    api_port = available_port()
    vite_port = available_port()
    while vite_port == api_port:
        vite_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    frontend_origin = f"http://127.0.0.1:{vite_port}"
    frontend_url = f"{frontend_origin}/?route=course-notes#student_id={STUDENT_ID}"
    environment = {
        **os.environ,
        "CAMPUS_DB_PATH": str(evidence / "campus.sqlite3"),
        "CAMPUS_CORS_ORIGINS": frontend_origin,
        "OPENAI_API_KEY": "",
        "VITE_API_BASE_URL": api_base_url,
    }
    api_log_path = evidence / "uvicorn.log"
    vite_log_path = evidence / "vite.log"
    errors_path = evidence / "browser-errors.json"
    api_process = None
    vite_process = None
    browser_errors: dict[str, list[str]] = {}

    with api_log_path.open("w", encoding="utf-8") as api_log, vite_log_path.open("w", encoding="utf-8") as vite_log:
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

            created_ids = {}
            for index, fixture in enumerate(FIXTURES):
                result = post_json(f"{api_base_url}/api/course-notes", {"student_id": STUDENT_ID, **fixture})
                item = result.get("item")
                if not isinstance(item, dict):
                    raise RuntimeError(f"课程笔记创建响应缺少 item：{result}")
                created_ids[("title", "body", "other")[index]] = int(item["id"])

            vite_process = subprocess.Popen(
                [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(vite_port), "--strictPort"],
                cwd=WEB_ROOT,
                env=environment,
                stdout=vite_log,
                stderr=subprocess.STDOUT,
                start_new_session=os.name == "posix",
            )
            wait_for_http(vite_process, f"{frontend_origin}/", vite_log_path, "Vite")

            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(
                        headless=True,
                        executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH") or None,
                    )
                except PlaywrightError as error:
                    raise RuntimeError(
                        "Playwright Chromium 不可用；请确认 `PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright` "
                        "指向预装浏览器，必要时设置 `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`。冒烟脚本不会自动安装浏览器。"
                    ) from error
                try:
                    context = browser.new_context(viewport={"width": 1440, "height": 1000})
                    page = context.new_page()
                    browser_errors = attach_browser_error_monitors(page)
                    try:
                        run_ui_flow(page, frontend_url, api_base_url, evidence, created_ids)
                        assert_no_browser_errors(browser_errors)
                    except PlaywrightTimeoutError as error:
                        screenshot(page, evidence, "failure-timeout")
                        raise RuntimeError(f"浏览器 UI 冒烟步骤超时：{error}") from error
                    except Exception:
                        screenshot(page, evidence, "failure")
                        raise
                    finally:
                        errors_path.write_text(
                            json.dumps(browser_errors, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8",
                        )
                        context.close()
                finally:
                    browser.close()
        finally:
            stop_process(vite_process)
            stop_process(api_process)
            database_path = evidence / "campus.sqlite3"
            for suffix in ("", "-wal", "-shm"):
                Path(f"{database_path}{suffix}").unlink(missing_ok=True)


def main() -> None:
    evidence = evidence_directory()
    try:
        run_smoke(evidence, load_dependencies())
    except Exception as error:
        for log_name in ("uvicorn.log", "vite.log", "browser-errors.json"):
            log = evidence / log_name
            if log.exists() and log.stat().st_size:
                print(f"\n{log_name}:\n{read_log(log)}", file=sys.stderr)
        raise SystemExit(f"课程笔记搜索 UI 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        "课程笔记搜索 UI 冒烟通过：验证标题命中、正文命中、无匹配、清除恢复、"
        "按课程过滤、打开精确笔记及首个正文命中；证据已保存在 "
        f"{evidence}。"
    )


if __name__ == "__main__":
    main()
