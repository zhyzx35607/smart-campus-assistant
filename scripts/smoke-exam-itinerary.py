"""用临时数据库运行真实浏览器流程，并验证考试记录可在 API 重启后读取。"""

import json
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


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def api_is_ready(api_url):
    try:
        with urlopen(f"{api_url}/api/health", timeout=1):
            return True
    except (URLError, TimeoutError):
        return False


def check_saved_exam(api_url):
    with urlopen(f"{api_url}/api/exam-itinerary?student_id=demo-001", timeout=3) as response:
        items = json.load(response)["items"]
    if len(items) != 1:
        raise RuntimeError(f"重启后应保留一场考试，实际为 {len(items)} 场。")
    exam = items[0]
    expected = {
        "title": "数据素养期末考试",
        "course": "数据素养",
        "start": "10:15",
        "location": "明理楼 305",
        "notes": "携带学生证",
    }
    for field, value in expected.items():
        if exam.get(field) != value:
            raise RuntimeError(f"重启后考试的 {field} 未保留预期值。")


def main():
    with tempfile.TemporaryDirectory(prefix="smoke-exam-itinerary-") as temporary:
        api_port = available_port()
        web_port = available_port()
        api_url = f"http://127.0.0.1:{api_port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(Path(temporary) / "campus.sqlite3")
        environment["CAMPUS_API_PORT"] = str(api_port)
        environment["CAMPUS_WEB_PORT"] = str(web_port)
        browser_store = Path(
            os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(WEB / ".playwright-cache"))
        ).resolve()
        environment["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_store)
        has_chromium = any(browser_store.glob("chromium-*/chrome-linux/chrome")) or any(
            browser_store.glob("chromium_headless_shell-*/chrome-linux/headless_shell")
        )
        if not has_chromium:
            subprocess.run(
                ["npx", "playwright", "install", "chromium"], cwd=WEB, env=environment, check=True,
            )
        subprocess.run(
            ["npm", "run", "smoke:exam-itinerary:playwright"],
            cwd=WEB,
            env=environment,
            check=True,
        )

        for _ in range(40):
            if not api_is_ready(api_url):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("浏览器冒烟结束后 API 仍在运行，无法验证真实重启。")

        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("重启后的 API 未能启动。")
                if api_is_ready(api_url):
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError("等待重启后的 API 超时。")
            check_saved_exam(api_url)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    print("真实应用新增、编辑、删除、按日期查看、刷新后倒计时、个人日历及 API 重启持久化验证通过。")


if __name__ == "__main__":
    main()
