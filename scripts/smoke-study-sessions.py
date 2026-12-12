#!/usr/bin/env python3
"""启动真实 API 和网页，浏览器创建复习任务并验证重启持久化。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for(url: str, process: subprocess.Popen, log_path: Path, description: str) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{description} 启动失败：\n{log_path.read_text(errors='replace')}")
        try:
            with urlopen(url, timeout=1):
                return
        except (URLError, TimeoutError):
            time.sleep(0.25)
    raise RuntimeError(f"等待{description}超时：\n{log_path.read_text(errors='replace')}")


def start(command: list[str], cwd: Path, environment: dict[str, str], log_path: Path) -> subprocess.Popen:
    with log_path.open("w") as output:
        return subprocess.Popen(command, cwd=cwd, env=environment, stdout=output, stderr=subprocess.STDOUT)


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def run_phase(phase: str, environment: dict[str, str]) -> None:
    phase_environment = {**environment, "STUDY_SESSIONS_PHASE": phase}
    subprocess.run(
        [
            "npm", "run", "test:browser", "--", "--config=playwright.study-sessions.config.ts",
            "e2e/study-sessions.spec.ts",
        ],
        cwd=WEB,
        env=phase_environment,
        check=True,
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="smoke-study-sessions-") as temporary:
        temporary_path = Path(temporary)
        api_port, web_port = free_port(), free_port()
        api_url = f"http://127.0.0.1:{api_port}"
        web_url = f"http://127.0.0.1:{web_port}"
        browsers = Path(
            os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(WEB / ".playwright-cache"))
        ).resolve()
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(temporary_path / "campus.sqlite3"),
            "CAMPUS_CORS_ORIGINS": web_url,
            "VITE_API_BASE_URL": api_url,
            "STUDY_SESSIONS_WEB_URL": web_url,
            "PLAYWRIGHT_BROWSERS_PATH": str(browsers),
        }
        has_chromium = any(browsers.glob("chromium-*/chrome-linux/chrome")) or any(
            browsers.glob("chromium_headless_shell-*/chrome-linux/headless_shell")
        )
        if not has_chromium:
            subprocess.run(["npx", "playwright", "install", "chromium"], cwd=WEB, env=environment, check=True)

        api_log, web_log = temporary_path / "api.log", temporary_path / "web.log"
        api_command = [
            sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port),
        ]
        api = web = None
        try:
            api = start(api_command, ROOT, environment, api_log)
            wait_for(f"{api_url}/api/health", api, api_log, "校园助手 API")
            web = start(
                ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"],
                WEB,
                environment,
                web_log,
            )
            wait_for(web_url, web, web_log, "学生网页")
            run_phase("create", environment)

            stop(api)
            api = start(api_command, ROOT, environment, api_log)
            wait_for(f"{api_url}/api/health", api, api_log, "重启后的校园助手 API")
            run_phase("restart", environment)
        except Exception:
            print(f"API 日志：\n{api_log.read_text(errors='replace')}", file=sys.stderr)
            print(f"网页日志：\n{web_log.read_text(errors='replace')}", file=sys.stderr)
            raise
        finally:
            stop(api)
            stop(web)

    print("真实首页复习安排创建、勾选及 API 重启持久化验证通过。")


if __name__ == "__main__":
    main()
