#!/usr/bin/env python3
"""通过正式 CLI 冒烟验证校园通知关键词与日期筛选。"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from smart_campus_assistant.notice_digest import load_notices


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run_cli(*arguments: str) -> str:
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "smart_campus_assistant.notice_digest",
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


def main() -> None:
    notices = load_notices()
    target_notice = next(
        notice
        for notice in notices
        if notice.title == "关于2026年春季学期期中教学检查工作的通知"
    )
    target_date = target_notice.published_at

    keyword_output = run_cli(
        "--date",
        target_date.isoformat(),
        "--keyword",
        "教学",
        "--keyword",
        "热水",
    )
    for expected in (
        "关于2026年春季学期期中教学检查工作的通知",
        "请各学院于4月15日前提交相关自查报告。",
        "星轨区学生公寓热水系统维护停水通告",
        "4月8日13:00-17:00将暂停热水供应",
    ):
        require(expected in keyword_output, f"多关键词 OR 匹配缺少预期内容：{expected}")
    require("弘深讲坛" not in keyword_output, "CLI 返回了不匹配的通知。")

    date_output = run_cli("--date", (target_date - timedelta(days=1)).isoformat())
    require(
        "没有符合条件的校园通知。" in date_output,
        "其他日期未返回空结果提示。",
    )
    for notice in notices:
        require(notice.title not in date_output, f"CLI 未排除非目标日期通知：{notice.title}")

    empty_output = run_cli(
        "--date",
        target_date.isoformat(),
        "--keyword",
        "不存在的校园通知",
    )
    require(
        "没有符合条件的校园通知。" in empty_output,
        "无结果时未输出预期的中文提示。",
    )

    print("校园通知 CLI 冒烟通过：多关键词 OR、今日筛选、非今日排除及无结果提示。")


if __name__ == "__main__":
    main()
