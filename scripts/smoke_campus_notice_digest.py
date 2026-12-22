#!/usr/bin/env python3
"""通过正式 CLI 冒烟验证校园通知关键词与日期筛选。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "notice_digest" / "notices.json"
TODAY_TITLES = {
    "课程调整及期末考试安排通知",
    "图书馆开放时间调整",
    "校园道路临时施工提示",
}
YESTERDAY_TITLE = "冬季安全用电提醒"
TOMORROW_TITLE = "校园志愿服务活动报名"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run_cli(notice_file: Path, *arguments: str) -> str:
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "smart_campus_assistant.notice_digest",
            "--file",
            str(notice_file),
            *arguments,
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    require(
        process.returncode == 0,
        f"通知 CLI 运行失败（退出码 {process.returncode}）：{process.stderr.strip()}",
    )
    return process.stdout


def make_today_fixture(destination: Path) -> None:
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    notices = payload.get("notices") if isinstance(payload, dict) else None
    require(isinstance(notices, list), "样例 JSON 缺少 notices 通知数组。")

    today = date.today()
    expected_titles = TODAY_TITLES | {YESTERDAY_TITLE, TOMORROW_TITLE}
    found_titles = {notice.get("title") for notice in notices if isinstance(notice, dict)}
    require(expected_titles <= found_titles, "样例通知缺少 smoke 所需的标题。")

    for notice in notices:
        if not isinstance(notice, dict):
            continue
        title = notice.get("title")
        if title in TODAY_TITLES:
            notice["published_at"] = today.isoformat()
        elif title == YESTERDAY_TITLE:
            notice["published_at"] = (today - timedelta(days=1)).isoformat()
        elif title == TOMORROW_TITLE:
            notice["published_at"] = (today + timedelta(days=1)).isoformat()

    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    with tempfile.TemporaryDirectory(
        prefix="campus-notice-digest-smoke-", dir=temporary_root
    ) as temporary_directory:
        notice_file = Path(temporary_directory) / "notices.json"
        make_today_fixture(notice_file)

        keyword_output = run_cli(notice_file, "--keyword", "考试", "--keyword", "图书馆")
        for expected in (
            "课程调整及期末考试安排通知",
            "相关课程的期末考试时间",
            "图书馆开放时间调整",
            "提前闭馆",
        ):
            require(expected in keyword_output, f"多关键词 OR 匹配缺少预期内容：{expected}")
        require("校园道路临时施工提示" not in keyword_output, "CLI 返回了不匹配的今日通知。")

        date_output = run_cli(notice_file, "--keyword", "校园")
        require("校园道路临时施工提示" in date_output, "今日通知未包含预期道路通知。")
        require("校园志愿服务活动报名" not in date_output, "CLI 未排除非今日的明日通知。")
        require("冬季安全用电提醒" not in date_output, "CLI 未排除非今日的昨日通知。")

        empty_output = run_cli(notice_file, "--keyword", "违规电器")
        require(
            "没有符合条件的校园通知。" in empty_output,
            "无结果时未输出预期的中文提示。",
        )

    print("校园通知 CLI 冒烟通过：多关键词 OR、今日筛选、非今日排除及无结果提示。")


if __name__ == "__main__":
    main()
