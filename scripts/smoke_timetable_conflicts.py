"""启动真实 FastAPI 服务并验证课表展示与时间冲突查询。"""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
TERM_START = "2026-09-07"
TERM_END = "2026-09-18"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def get_json(url: str) -> dict:
    with urlopen(url, timeout=3) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象：{url}")
    return result


def post_json(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=3) as response:
        if response.status != 200:
            raise RuntimeError(f"请求失败，HTTP {response.status}：{url}")
        result = json.load(response)
    if not isinstance(result, dict):
        raise TypeError(f"接口未返回 JSON 对象：{url}")
    return result


def wait_for_api(process: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"FastAPI 服务提前退出：\n{log_path.read_text(encoding='utf-8')}")
        try:
            if get_json(f"{base_url}/api/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    raise RuntimeError(f"等待 FastAPI 服务超时：\n{log_path.read_text(encoding='utf-8')}")


def insert_test_data(database_path: Path) -> None:
    overlap_student = "smoke-overlap"
    clear_student = "smoke-clear"
    weekly_student = "smoke-weekly"
    empty_student = "smoke-empty"
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executemany(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            [
                (overlap_student, "冲突冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
                (clear_student, "无冲突冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
                (weekly_student, "每周课表冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
                (empty_student, "无课程冒烟测试学期", TERM_START, TERM_END, "Asia/Shanghai"),
            ],
        )
        schedules = [
            (91001, overlap_student, 1, "course", "重叠课程甲", "orbit-101", "09:00", "10:00", None),
            (91002, overlap_student, 1, "course", "重叠课程乙", "orbit-204", "09:30", "10:30", None),
            (91003, overlap_student, 1, "course", "相邻课程", "light-201", "10:30", "11:30", None),
            (91004, clear_student, 1, "course", "无冲突课程", "orbit-101", "12:00", "13:00", None),
            (91005, weekly_student, 4, "course", "周四课程", "light-201", "14:00", "15:00", None),
            (91006, weekly_student, 1, "course", "周一后段课程", "orbit-204", "10:00", "11:00", None),
            (91007, weekly_student, 3, "course", "周三课程", "orbit-204", "09:00", "10:00", None),
            (91008, weekly_student, 1, "course", "周一前段课程", "orbit-101", "08:00", "09:00", None),
            (91009, weekly_student, 2, "course", "周二课程", "orbit-101", "11:00", "12:00", None),
        ]
        db.executemany("INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", schedules)
        db.executemany(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) VALUES (?, ?, ?)",
            [(schedule_id, "1-2", None) for schedule_id, *_ in schedules],
        )


def check_conflicts(base_url: str) -> None:
    overlap_result = get_json(
        f"{base_url}/api/course-calendar/conflicts?"
        f"{urlencode({'student_id': 'smoke-overlap'})}"
    )
    conflicts = overlap_result.get("conflicts")
    if not isinstance(conflicts, list) or overlap_result.get("conflict_count") != len(conflicts):
        raise RuntimeError(f"冲突接口缺少一致的 conflict_count/conflicts：{overlap_result}")
    if len(conflicts) != 2:
        raise RuntimeError(f"两周课表应每周报告一组冲突，实际为 {len(conflicts)} 组：{conflicts}")

    expected_dates = {"2026-09-07", "2026-09-14"}
    actual_dates = set()
    for conflict in conflicts:
        actual_dates.add(conflict.get("date"))
        courses = conflict.get("courses", [])
        titles = {course.get("title") for course in courses}
        if titles != {"重叠课程甲", "重叠课程乙"}:
            raise RuntimeError(f"冲突对不符或相邻课程被误报：{conflict}")
        if (conflict.get("overlap_start"), conflict.get("overlap_end")) != ("09:30", "10:00"):
            raise RuntimeError(f"冲突时段不符：{conflict}")
        if not TERM_START <= conflict.get("date", "") <= TERM_END:
            raise RuntimeError(f"冲突日期超出测试学期：{conflict}")
    if actual_dates != expected_dates:
        raise RuntimeError(f"每周冲突日期不符：{actual_dates}")

    clear_result = get_json(
        f"{base_url}/api/course-calendar/conflicts?"
        f"{urlencode({'student_id': 'smoke-clear'})}"
    )
    if clear_result.get("conflict_count") != 0 or clear_result.get("conflicts") != []:
        raise RuntimeError(f"无冲突课表应明确返回 conflict_count=0/conflicts=[]：{clear_result}")


def chat(base_url: str, student_id: str, message: str) -> tuple[dict, str]:
    result = post_json(
        f"{base_url}/api/chat",
        {"message": message, "student_id": student_id},
    )
    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError(f"/api/chat 未返回非空 answer：{result}")
    if not re.search(r"[\u4e00-\u9fff]", answer):
        raise RuntimeError(f"/api/chat answer 应为中文展示文本：{answer!r}")
    return result, answer


def chat_items(result: dict, context: str) -> list[dict]:
    data = result.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise TypeError(f"{context}的 /api/chat data.items 不存在或格式错误：{result}")
    if not all(isinstance(item, dict) for item in items):
        raise RuntimeError(f"{context}的 /api/chat data.items 含有无效课程：{items}")
    return items


def assert_optional_chat_conflicts(result: dict, expected_conflict_count: int) -> None:
    data = result.get("data")
    if not isinstance(data, dict) or "conflicts" not in data:
        return
    conflicts = data["conflicts"]
    if not isinstance(conflicts, list):
        raise TypeError(f"/api/chat data.conflicts 应为列表：{result}")
    if len(conflicts) != expected_conflict_count:
        raise RuntimeError(
            f"/api/chat 冲突数应为 {expected_conflict_count}，实际为 {len(conflicts)}：{conflicts}"
        )
    if "conflict_count" in data and data["conflict_count"] != len(conflicts):
        raise RuntimeError(f"/api/chat conflict_count/conflicts 不一致：{data}")
    if expected_conflict_count:
        for conflict in conflicts:
            titles = {course.get("title") for course in conflict.get("courses", [])}
            if titles != {"重叠课程甲", "重叠课程乙"}:
                raise RuntimeError(f"/api/chat 冲突课程不符：{conflict}")
            if (conflict.get("overlap_start"), conflict.get("overlap_end")) != ("09:30", "10:00"):
                raise RuntimeError(f"/api/chat 冲突时段不符：{conflict}")


def check_chat_weekly_display(base_url: str) -> None:
    result, answer = chat(base_url, "smoke-weekly", "请展示我这一周的课程安排，按星期和上课时间排序。")
    expected = [
        (1, "08:00", "周一前段课程"),
        (1, "10:00", "周一后段课程"),
        (2, "11:00", "周二课程"),
        (3, "09:00", "周三课程"),
        (4, "14:00", "周四课程"),
    ]
    items = chat_items(result, "一周课表展示")
    actual = [(item.get("weekday"), item.get("start"), item.get("title")) for item in items]
    if actual != expected:
        raise RuntimeError(f"/api/chat 一周课程应按星期和时间排序：{actual}")

    previous_position = -1
    for weekday, start, title in expected:
        title_position = answer.find(title)
        day_label = f"周{'一二三四五六日'[weekday - 1]}"
        alternate_day_label = f"星期{'一二三四五六日'[weekday - 1]}"
        if title_position < 0 or title_position <= previous_position:
            raise RuntimeError(f"/api/chat answer 未按星期/时间顺序展示课程 {title}：{answer}")
        if start not in answer:
            raise RuntimeError(f"/api/chat answer 未展示课程时间 {start}（{title}）：{answer}")
        if day_label not in answer and alternate_day_label not in answer:
            raise RuntimeError(f"/api/chat answer 未标明{day_label}：{answer}")
        previous_position = title_position


def check_chat_overlap_display(base_url: str) -> None:
    result, answer = chat(base_url, "smoke-overlap", "请检查我的一周课表有没有时间冲突。")
    for expected in ("重叠课程甲", "重叠课程乙", "09:30", "10:00"):
        if expected not in answer:
            raise RuntimeError(f"/api/chat 冲突回答未展示 {expected!r}：{answer}")
    if not any(term in answer for term in ("冲突", "时间重叠", "重叠时段")):
        raise RuntimeError(f"/api/chat 冲突回答未明确说明重叠：{answer}")
    assert_optional_chat_conflicts(result, 2)


def check_chat_clear_and_empty(base_url: str) -> None:
    clear_result, clear_answer = chat(
        base_url, "smoke-clear", "请检查我的一周课表有没有时间冲突。"
    )
    if not any(
        phrase in clear_answer
        for phrase in ("无冲突", "没有冲突", "未发现冲突", "暂无冲突", "不存在时间冲突")
    ):
        raise RuntimeError(f"/api/chat 无冲突课表应明确提示无冲突：{clear_answer}")
    assert_optional_chat_conflicts(clear_result, 0)

    empty_result, empty_answer = chat(base_url, "smoke-empty", "请查询我的一周课表。")
    if chat_items(empty_result, "无课程课表"):
        raise RuntimeError(f"无课程学生的 /api/chat data.items 应为空：{empty_result}")
    if not any(
        phrase in empty_answer
        for phrase in (
            "暂无课程", "没有课程", "无课程", "没有课表安排", "未找到课程", "没有课",
            "未查询到符合条件的课程或考试安排",
        )
    ):
        raise RuntimeError(f"/api/chat 无课程课表应明确提示没有课程：{empty_answer}")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None:
        return
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> None:
    with tempfile.TemporaryDirectory(
        prefix="timetable-conflicts-smoke-", dir=os.environ.get("TMPDIR") or None
    ) as temporary:
        temp_dir = Path(temporary)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        database_path = temp_dir / "campus.sqlite3"
        environment = {
            **os.environ,
            "CAMPUS_DB_PATH": str(database_path),
            "OPENAI_API_KEY": "",
        }
        process = None
        log_path = temp_dir / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log_file:
            try:
                process = subprocess.Popen(
                    [
                        sys.executable, "-m", "uvicorn", "server.main:app",
                        "--host", "127.0.0.1", "--port", str(port),
                    ],
                    cwd=ROOT,
                    env=environment,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                )
                wait_for_api(process, base_url, log_path)
                insert_test_data(database_path)
                check_conflicts(base_url)
                check_chat_weekly_display(base_url)
                check_chat_overlap_display(base_url)
                check_chat_clear_and_empty(base_url)
            except Exception:
                if log_path.exists():
                    print(f"FastAPI 日志：\n{log_path.read_text(encoding='utf-8', errors='replace')}", file=sys.stderr)
                raise
            finally:
                stop_process(process)

    print("真实课表冒烟通过：周课表顺序、冲突明细、无冲突及无课程提示均符合预期。")


if __name__ == "__main__":
    main()
