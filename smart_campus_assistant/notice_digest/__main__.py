"""Command-line interface for the campus notice digest."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .deadlines import extract_deadline_tasks, format_deadline_tasks
from .digest import DEFAULT_NOTICE_PATH, filter_notices, format_notices, load_notices


def main() -> None:
    parser = argparse.ArgumentParser(description="按日期和关键词筛选校园通知")
    parser.add_argument(
        "--file",
        type=Path,
        help="可选的通知 JSON 文件；省略时读取仓库共享通知来源",
    )
    parser.add_argument(
        "--keyword",
        action="append",
        default=[],
        help="标题或正文包含的关键词；可重复指定，多个关键词按 OR 匹配",
    )
    parser.add_argument("--date", help="通知发布日期（YYYY-MM-DD），默认今天")
    parser.add_argument(
        "--tasks",
        action="store_true",
        help="从筛选后的校园通知中提取截止待办",
    )
    parser.add_argument(
        "--format",
        choices=("terminal", "markdown"),
        default="terminal",
        help="截止待办输出格式：terminal（终端，默认）或 markdown（Markdown）",
    )
    args = parser.parse_args()

    try:
        if args.date is None:
            target_date = date.today()
        else:
            try:
                target_date = date.fromisoformat(args.date)
            except ValueError as error:
                raise ValueError("--date 必须使用 YYYY-MM-DD 格式") from error
            if target_date.isoformat() != args.date:
                raise ValueError("--date 必须使用 YYYY-MM-DD 格式")
        notices = load_notices(args.file)
    except OSError as error:
        parser.error(f"无法读取通知来源：{error}")
    except json.JSONDecodeError as error:
        parser.error(f"通知来源不是有效 JSON：{error}")
    except ValueError as error:
        parser.error(str(error))

    selected = filter_notices(notices, args.keyword, target_date)
    if args.tasks:
        source = args.file if args.file is not None else DEFAULT_NOTICE_PATH
        try:
            source_label = str(source.relative_to(Path.cwd()))
        except ValueError:
            source_label = str(source)
        tasks = extract_deadline_tasks(selected)
        print(
            format_deadline_tasks(
                tasks,
                target_date,
                source=source_label,
                markdown=args.format == "markdown",
            )
        )
    else:
        print(format_notices(selected, target_date))


if __name__ == "__main__":
    main()
