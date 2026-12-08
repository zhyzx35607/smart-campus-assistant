"""演练学生登记考试、打印行程和后端进程重启后的数据恢复。"""

import json
import os
import re
import shutil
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
    except URLError:
        return False


def wait_for_api(process, api_url):
    for _ in range(40):
        if process.poll() is not None:
            raise RuntimeError("重启后的 API 未能启动。")
        if api_is_ready(api_url):
            return
        time.sleep(0.25)
    raise RuntimeError("等待重启后的 API 超时。")


def check_printed_pdf():
    pdf = WEB / "test-results" / "exam-itinerary.pdf"
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise RuntimeError("浏览器没有生成考试行程打印 PDF。")
    try:
        if not shutil.which("pdftotext") or not shutil.which("pdfinfo"):
            return
        metadata = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
        pages = re.search(r"^Pages:\s+(\d+)$", metadata, re.MULTILINE)
        text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
        for value in ("个人考试行程单", "明理楼 204 教室", "黑色签字笔", "跨页验证第 14 场考试"):
            if value not in text:
                raise RuntimeError(f"打印 PDF 缺少内容：{value}")
        if not pages or int(pages.group(1)) < 2:
            raise RuntimeError("打印 PDF 未按预期分页。")
        print(f"打印 PDF 含中文、地点和携带物品，共 {pages.group(1)} 页。")
    finally:
        pdf.unlink(missing_ok=True)


def check_persisted_exams(api_url):
    with urlopen(f"{api_url}/api/exam-itinerary?student_id=demo-001", timeout=3) as response:
        items = json.load(response)["items"]
    if len(items) != 2:
        raise RuntimeError(f"重启后应保留两场考试，实际为 {len(items)} 场。")
    by_title = {item["title"]: item for item in items}
    edited = by_title.get("媒介史闭卷考")
    if not edited or edited["start"] != "11:00" or edited["duration_minutes"] != 90:
        raise RuntimeError("重启后未保留修改后的考试时间。")
    if by_title["数据素养综合应用考核"]["packing_items"] != "校园卡\n黑色签字笔":
        raise RuntimeError("重启后未保留自填携带物品。")
    if any(item["conflicts_with"] for item in items):
        raise RuntimeError("修改时间后仍存在错误的冲突提示。")


def main():
    with tempfile.TemporaryDirectory(prefix=".smoke-exam-itinerary-", dir=ROOT) as temporary:
        api_port = available_port()
        web_port = available_port()
        api_url = f"http://127.0.0.1:{api_port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(Path(temporary) / "campus.sqlite3")
        environment["CAMPUS_API_PORT"] = str(api_port)
        environment["CAMPUS_WEB_PORT"] = str(web_port)
        environment["PLAYWRIGHT_BROWSERS_PATH"] = ".playwright-cache"
        subprocess.run(["npm", "run", "smoke:exam-itinerary:playwright"], cwd=WEB, env=environment, check=True)
        check_printed_pdf()

        for _ in range(40):
            if not api_is_ready(api_url):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("浏览器冒烟结束后原 API 进程仍在运行，无法验证真实重启。")

        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_api(process, api_url)
            check_persisted_exams(api_url)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    print("学生入口新增、编辑、删除、冲突提示、首页展示和 API 重启持久化验证通过。")


if __name__ == "__main__":
    main()
