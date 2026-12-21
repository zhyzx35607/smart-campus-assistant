"""Exercise course-material bundle download through the real H5 interface."""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
STUDENT_ID = "demo-001"
TARGET_COURSE = "数据素养"
OTHER_COURSE = "星图设计"


@dataclass(frozen=True)
class Fixture:
    course: str
    name: str
    content: bytes


SELECTED_FIXTURES = (
    Fixture(
        TARGET_COURSE,
        "数据素养-第一章讲义.txt",
        "COURSE-BUNDLE-LECTURE-ONE\n中文内容\n".encode("utf-8"),
    ),
    Fixture(TARGET_COURSE, "数据素养-第二章作业.txt", b"COURSE-BUNDLE-ASSIGNMENT-TWO\n"),
)
UNSELECTED_SAME_COURSE = Fixture(
    TARGET_COURSE,
    "数据素养-未选择资料.txt",
    b"COURSE-BUNDLE-UNSELECTED-SAME-COURSE\n",
)
OTHER_COURSE_FIXTURE = Fixture(
    OTHER_COURSE,
    "星图设计-参考资料.txt",
    b"COURSE-BUNDLE-DIFFERENT-COURSE\n",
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
    configured = os.environ.get("CAMPUS_COURSE_MATERIAL_BUNDLE_SMOKE_EVIDENCE_DIR")
    if configured:
        destination = Path(configured).expanduser().resolve()
        destination.mkdir(parents=True, exist_ok=True)
    else:
        destination = Path(tempfile.mkdtemp(prefix="campus-course-material-bundle-smoke-"))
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


def write_fixtures(evidence: Path) -> dict[Fixture, Path]:
    fixture_directory = evidence / "fixtures"
    fixture_directory.mkdir(parents=True, exist_ok=True)
    fixtures = (*SELECTED_FIXTURES, UNSELECTED_SAME_COURSE, OTHER_COURSE_FIXTURE)
    paths = {}
    for fixture in fixtures:
        path = fixture_directory / fixture.name
        path.write_bytes(fixture.content)
        paths[fixture] = path
    return paths


def attach_browser_error_monitors(page):
    errors = {
        "console": [],
        "page": [],
        "request": [],
        "response": [],
    }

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
    failures = []
    for category, messages in errors.items():
        if messages:
            failures.append(f"{category}:\n  " + "\n  ".join(messages))
    if failures:
        raise RuntimeError("浏览器运行期间出现错误：\n" + "\n".join(failures))


def select_course(page, course: str) -> None:
    selector = page.locator("#course-files-course")
    try:
        selector.select_option(label=course, timeout=20_000)
    except Exception as error:
        options = selector.locator("option").all_text_contents()
        raise RuntimeError(f"课程下拉框中找不到 {course!r}；当前选项：{options}") from error


def card_for_file(page, fixture: Fixture):
    cards = page.locator("#course-files-list [data-course-file]")
    card = cards.filter(has_text=fixture.name)
    try:
        card.first.wait_for(state="visible", timeout=10_000)
    except Exception as error:
        visible_names = cards.all_text_contents()
        raise RuntimeError(
            f"课程 {fixture.course!r} 中没有显示资料 {fixture.name!r}；当前卡片：{visible_names}"
        ) from error
    if card.count() != 1:
        raise RuntimeError(f"资料 {fixture.name!r} 在 UI 中出现 {card.count()} 次，预期恰好一次。")
    return card.first


def upload_fixture(page, fixture: Fixture, path: Path) -> None:
    select_course(page, fixture.course)
    form = page.locator("#course-files-form")
    form.locator('[name="file"]').set_input_files(str(path))
    form.locator('button[type="submit"]').click()
    feedback = page.locator("#course-files-feedback")
    try:
        feedback.get_by_text("资料已添加。", exact=True).wait_for(timeout=15_000)
    except Exception as error:
        raise RuntimeError(f"上传资料 {fixture.name!r} 后没有收到成功提示：{feedback.text_content()!r}") from error
    card_for_file(page, fixture)


def file_select_checkbox(card, fixture: Fixture):
    stable = card.locator('[data-course-file-select]')
    if stable.count() == 1:
        return stable
    fallback = card.locator('input[type="checkbox"]')
    if fallback.count() == 1:
        return fallback
    raise RuntimeError(
        f"资料 {fixture.name!r} 没有恰好一个文件选择框；"
        f"期望 `[data-course-file-select]` 或卡片内的 checkbox，实际 {fallback.count()} 个。"
    )


def select_exact_files(page, fixtures: tuple[Fixture, ...]) -> None:
    if len(fixtures) != 2:
        raise ValueError("本烟测必须选择恰好两个资料文件。")
    for fixture in fixtures:
        card = card_for_file(page, fixture)
        checkbox = file_select_checkbox(card, fixture)
        checkbox.check()
        if not checkbox.is_checked():
            raise RuntimeError(f"资料 {fixture.name!r} 的选择框未成功选中。")

    selected = page.locator(
        '#course-files-list [data-course-file] input[type="checkbox"]:checked'
    )
    if selected.count() != len(fixtures):
        raise RuntimeError(f"UI 中选中了 {selected.count()} 个资料，预期恰好 {len(fixtures)} 个。")


def bundle_download_button(page):
    selectors = (
        "#course-files-download-bundle",
        "#course-files-download-archive",
        "[data-course-files-download]",
    )
    for selector in selectors:
        candidate = page.locator(selector)
        if candidate.count() == 1:
            return candidate
    semantic = page.get_by_role("button", name=r"下载.*(课程资料|资料).*(ZIP|zip|归档|打包)?")
    if semantic.count() == 1:
        return semantic
    raise RuntimeError(
        "找不到课程资料打包下载按钮；期望 `#course-files-download-bundle`、"
        "`#course-files-download-archive` 或 `[data-course-files-download]`。"
    )


def validate_archive(downloaded_path: Path, selected: tuple[Fixture, ...]) -> None:
    expected_paths = {f"{fixture.course}/{fixture.name}" for fixture in selected}
    try:
        with zipfile.ZipFile(downloaded_path) as archive:
            bad_member = archive.testzip()
            if bad_member is not None:
                raise RuntimeError(f"ZIP 成员 CRC 校验失败：{bad_member}")
            members = archive.namelist()
            if len(members) != len(set(members)):
                raise RuntimeError(f"ZIP 中存在重复成员：{members}")
            unsafe_members = []
            for member in members:
                normalized = member.replace("\\", "/")
                path = PurePosixPath(normalized)
                if (
                    normalized.startswith("/")
                    or path.is_absolute()
                    or any(part in ("", ".", "..") for part in path.parts)
                ):
                    unsafe_members.append(member)
            if unsafe_members:
                raise RuntimeError(f"ZIP 中存在不安全路径：{unsafe_members}")
            if set(members) != expected_paths:
                raise RuntimeError(
                    "ZIP 成员与恰好选中的资料不一致。\n"
                    f"预期：{sorted(expected_paths)}\n实际：{sorted(members)}"
                )
            for fixture in selected:
                member = f"{fixture.course}/{fixture.name}"
                if archive.read(member) != fixture.content:
                    raise RuntimeError(f"ZIP 成员内容与原文件不一致：{member}")
    except zipfile.BadZipFile as error:
        raise RuntimeError(f"下载文件不是有效 ZIP：{downloaded_path}") from error


def run_ui_flow(page, frontend_url: str, fixture_paths: dict[Fixture, Path], evidence: Path) -> None:
    errors = attach_browser_error_monitors(page)
    page.goto(frontend_url, wait_until="domcontentloaded", timeout=30_000)
    page.locator("#course-files").wait_for(state="visible", timeout=20_000)
    page.locator("#course-files-course").wait_for(state="visible", timeout=20_000)
    page.locator("#course-files-list").wait_for(state="visible", timeout=20_000)
    select_course(page, TARGET_COURSE)

    for fixture in (*SELECTED_FIXTURES, UNSELECTED_SAME_COURSE):
        upload_fixture(page, fixture, fixture_paths[fixture])
    upload_fixture(page, OTHER_COURSE_FIXTURE, fixture_paths[OTHER_COURSE_FIXTURE])

    select_course(page, TARGET_COURSE)
    target_cards = page.locator("#course-files-list [data-course-file]")
    if target_cards.count() != 3:
        raise RuntimeError(f"目标课程应显示 3 份资料，实际显示 {target_cards.count()} 份。")
    if target_cards.filter(has_text=OTHER_COURSE_FIXTURE.name).count():
        raise RuntimeError("课程资料列表错误地显示了其他课程的资料。")

    select_exact_files(page, SELECTED_FIXTURES)
    button = bundle_download_button(page)
    if button.is_disabled():
        raise RuntimeError("选中两个资料后，课程资料打包下载按钮仍不可用。")
    try:
        with page.expect_download(timeout=20_000) as download_info:
            button.click()
        download = download_info.value
    except Exception as error:
        raise RuntimeError("点击课程资料打包下载按钮后没有产生 ZIP 下载。") from error

    filename = download.suggested_filename
    if not filename.casefold().endswith(".zip"):
        raise RuntimeError(f"课程资料归档文件名不是 ZIP：{filename!r}")
    downloaded_path = evidence / filename
    download.save_as(str(downloaded_path))
    if download.failure():
        raise RuntimeError(f"浏览器下载课程资料归档失败：{download.failure()}")
    validate_archive(downloaded_path, SELECTED_FIXTURES)
    page.screenshot(path=str(evidence / "course-material-bundle.png"), full_page=True)
    assert_no_browser_errors(errors)


def run_smoke(evidence: Path, dependencies) -> None:
    PlaywrightError, PlaywrightTimeoutError, sync_playwright = dependencies
    npm = require_frontend_prerequisites()
    fixture_paths = write_fixtures(evidence)

    api_port = available_port()
    api_base_url = f"http://127.0.0.1:{api_port}"
    vite_port = available_port()
    while vite_port == api_port:
        vite_port = available_port()
    frontend_origin = f"http://127.0.0.1:{vite_port}"
    frontend_url = f"{frontend_origin}/?route=course-files#student_id={STUDENT_ID}"
    database_path = evidence / "campus.sqlite3"
    environment = {
        **os.environ,
        "CAMPUS_DB_PATH": str(database_path),
        "CAMPUS_CORS_ORIGINS": frontend_origin,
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
        wait_for_http(vite_process, f"{frontend_origin}/", vite_log_path, "Vite")

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as error:
                raise RuntimeError(
                    "Playwright Chromium 不可用；请确认 `PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright` "
                    "指向预装浏览器。冒烟脚本不会自动安装浏览器。"
                ) from error
            try:
                context = browser.new_context(
                    accept_downloads=True,
                    viewport={"width": 1440, "height": 1000},
                )
                page = context.new_page()
                try:
                    run_ui_flow(page, frontend_url, fixture_paths, evidence)
                except PlaywrightTimeoutError as error:
                    raise RuntimeError(f"浏览器 UI 冒烟步骤超时：{error}") from error
                finally:
                    context.close()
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
        raise SystemExit(f"课程资料 ZIP 打包 UI 冒烟失败：{error}\n证据目录：{evidence}") from error

    print(
        "真实 H5 课程资料 ZIP 打包冒烟通过：上传了两个目标课程资料、"
        "一个同课程未选资料和一个其他课程资料，归档仅包含选中的两个文件且内容一致。"
    )


if __name__ == "__main__":
    main()
