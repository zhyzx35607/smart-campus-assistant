"""Run the real timetable-conflict browser test with isolated local services."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "web-h5"
TEST_FILE = "e2e/timetable-conflicts.spec.ts"


def available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def require_prerequisites() -> tuple[str, str]:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("找不到 npm；请先安装 Node.js/npm。")
    if not (WEB_ROOT / "node_modules" / "@playwright" / "test" / "package.json").is_file():
        raise RuntimeError(
            "找不到 web-h5 的 Playwright 依赖；请先在 `web-h5` 目录运行 `npm ci`。"
            "冒烟脚本不会自动安装前端依赖。"
        )

    try:
        subprocess.run(
            [sys.executable, "-m", "uvicorn", "--version"],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(
            f"当前 Python 环境缺少 uvicorn；请使用能运行 `{sys.executable} -m uvicorn` 的环境。"
        ) from error

    browser_cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(
        Path.home() / ".cache" / "ms-playwright"
    )
    if browser_cache != "0":
        cache_path = Path(browser_cache).expanduser()
        if not cache_path.is_dir() or not any(
            entry.is_dir() and "chromium" in entry.name.casefold()
            for entry in cache_path.iterdir()
        ):
            raise RuntimeError(
                f"Playwright Chromium 缓存不可用：{cache_path}。"
                "请先单独安装 Chromium；此冒烟脚本不会下载浏览器。"
            )
    return npm, browser_cache


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(process.pid, 15)
        except ProcessLookupError:
            return
    else:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, 9)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.wait()


def run_smoke(npm: str, browser_cache: str) -> None:
    temporary_root = Path(
        os.environ.get("TMPDIR") or os.environ.get("TMP") or tempfile.gettempdir()
    ).expanduser()
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="timetable-conflict-check-", dir=temporary_root
    ) as temporary:
        temp_dir = Path(temporary)
        api_port = available_port()
        web_port = available_port()
        while web_port == api_port:
            web_port = available_port()

        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(temp_dir / "campus.sqlite3"),
            "CAMPUS_API_PORT": str(api_port),
            "CAMPUS_WEB_PORT": str(web_port),
            "CAMPUS_PYTHON_EXECUTABLE": sys.executable,
            "CAMPUS_CORS_ORIGINS": f"http://127.0.0.1:{web_port}",
            "OPENAI_API_KEY": "",
            "PLAYWRIGHT_BROWSERS_PATH": browser_cache,
            "TMPDIR": str(temp_dir),
            "TMP": str(temp_dir),
            "TEMP": str(temp_dir),
        }
        output_dir = temp_dir / "playwright-results"
        command = [
            npm,
            "run",
            "test:browser",
            "--",
            "--output",
            str(output_dir),
            TEST_FILE,
        ]
        print(
            f"运行真实课表冲突浏览器测试：API 端口 {api_port}，"
            f"Web 端口 {web_port}，临时数据库 {environment['CAMPUS_DB_PATH']}"
        )
        process = None
        try:
            process = subprocess.Popen(
                command,
                cwd=WEB_ROOT,
                env=environment,
                start_new_session=os.name == "posix",
            )
            result = process.wait()
        finally:
            stop_process(process)
        if result:
            raise RuntimeError(f"Playwright 浏览器测试失败，退出码：{result}。")


def main() -> None:
    try:
        npm, browser_cache = require_prerequisites()
        run_smoke(npm, browser_cache)
    except Exception as error:
        raise SystemExit(f"课表冲突检查冒烟失败：{error}") from error
    print("真实课表冲突 Playwright 冒烟通过；临时数据库及测试结果已清理。")


if __name__ == "__main__":
    main()
