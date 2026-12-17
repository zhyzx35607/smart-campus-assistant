"""通过真实 FastAPI 进程冒烟验证空闲教室容量筛选。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def read_json(url: str) -> dict:
    try:
        with urlopen(url, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code}：{detail or url}") from error
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RuntimeError(f"请求失败：{url}；{error}") from error
    if not isinstance(payload, dict):
        raise RuntimeError(f"接口未返回 JSON 对象：{url}")
    return payload


def log_contents(log_path: Path) -> str:
    if not log_path.exists():
        return "（暂无服务日志）"
    contents = log_path.read_text(encoding="utf-8", errors="replace").strip()
    return contents or "（服务日志为空）"


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    latest_error = "尚未收到健康检查响应"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_contents(log_path)}")
        try:
            if read_json(f"{base_url}/api/health").get("status") == "ok":
                return
            latest_error = "健康检查未返回 status=ok"
        except RuntimeError as error:
            latest_error = str(error)
        time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 健康检查超时：{latest_error}\n{log_contents(log_path)}")


def query_rooms(base_url: str, **parameters: str) -> dict:
    return read_json(f"{base_url}/api/room-finder?{urlencode(parameters)}")


def response_items(result: dict, scenario: str) -> list[dict]:
    items = result.get("items")
    if not isinstance(items, list):
        raise RuntimeError(f"{scenario}：接口响应缺少 items 数组：{result}")
    return items


def check_queries(base_url: str) -> None:
    occupied_slot = query_rooms(
        base_url,
        student_id="demo-003",
        date="2026-11-04",
        start="14:00",
        end="15:00",
    )
    occupied_items = response_items(occupied_slot, "检查其他学生课程占用")
    if occupied_slot.get("conflicts"):
        raise RuntimeError(f"demo-003 不应有个人课程冲突：{occupied_slot['conflicts']}")
    if not occupied_items:
        raise RuntimeError("检查其他学生课程占用：没有返回其他可用教室，无法确认占用排除逻辑。")
    if any(room.get("id") == "orbit-204" for room in occupied_items):
        raise RuntimeError("2026-11-04 14:00–15:00 的结果仍包含 demo-001 上课占用的 orbit-204。")

    capacity_result = query_rooms(
        base_url,
        student_id="demo-001",
        date="2026-11-04",
        start="09:00",
        end="10:00",
        min_capacity="48",
    )
    capacity_items = response_items(capacity_result, "检查最小容量筛选")
    if not capacity_items:
        raise RuntimeError("min_capacity=48 未返回示例教室。")
    for room in capacity_items:
        if not room.get("name") or not room.get("location"):
            raise RuntimeError(f"容量筛选结果缺少教室名称：{room}")
        if not isinstance(room.get("capacity"), int) or room["capacity"] < 48:
            raise RuntimeError(f"容量筛选返回了容量不足 48 的教室：{room}")
        if room.get("available_from") != "09:00" or room.get("available_until") != "10:00":
            raise RuntimeError(f"容量筛选结果缺少正确的可用起止时间：{room}")

    too_large_result = query_rooms(
        base_url,
        student_id="demo-001",
        date="2026-11-04",
        start="09:00",
        end="10:00",
        min_capacity="61",
    )
    if response_items(too_large_result, "检查无符合容量条件的教室"):
        raise RuntimeError("min_capacity=61 时应无符合条件教室，但 items 不为空。")


def stop_process(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> None:
    temporary_root = Path(tempfile.gettempdir()).resolve()
    configured_temporary_root = os.environ.get("TMPDIR")
    if configured_temporary_root and temporary_root != Path(configured_temporary_root).resolve():
        raise RuntimeError("无法使用 TMPDIR；为避免在其他目录写入临时文件，已停止运行。")
    try:
        temporary_root.relative_to(ROOT)
    except ValueError:
        pass
    else:
        raise RuntimeError("TMPDIR 位于仓库内；为避免在仓库写入临时文件，已停止运行。")

    with tempfile.TemporaryDirectory(prefix="smoke-available-rooms-") as temporary:
        temp_dir = Path(temporary).resolve()
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["CAMPUS_DB_PATH"] = str(temp_dir / "campus.sqlite3")
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        log_path = temp_dir / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log_file:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "server.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=ROOT,
                env=environment,
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_for_api(process, base_url, log_path)
                check_queries(base_url)
            finally:
                stop_process(process)

    print("空闲教室真实 HTTP 冒烟通过：课程占用排除、容量筛选及无匹配结果均符合预期。")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"空闲教室端到端冒烟失败：{error}", file=sys.stderr)
        sys.exit(1)
