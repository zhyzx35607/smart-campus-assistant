"""Command-line interface for the campus notice digest."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .application_guide import extract_application_guides, format_application_guides
from .deadlines import extract_deadline_tasks, format_deadline_tasks
from .digest import DEFAULT_NOTICE_PATH, filter_notices, format_notices, load_notices


class _ChineseHelpFormatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix="用法：")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m smart_campus_assistant.notice_digest",
        description="按发布日期和关键词筛选校园通知，可生成截止事项清单或办事指南。",
        formatter_class=_ChineseHelpFormatter,
        add_help=False,
    )
    options = parser.add_argument_group("选项")
    options.add_argument("-h", "--help", action="help", help="显示帮助并退出")
    options.add_argument(
        "--file",
        type=Path,
        metavar="通知文件",
        help="通知 JSON 文件，默认读取仓库共享通知来源",
    )
    options.add_argument(
        "--keyword",
        action="append",
        default=[],
        metavar="关键词",
        help="可重复指定，标题或正文包含任一关键词即可匹配",
    )
    options.add_argument("--date", metavar="YYYY-MM-DD", help="通知发布日期，默认今天")
    modes = options.add_mutually_exclusive_group()
    modes.add_argument(
        "--tasks",
        action="store_true",
        help="从筛选后的校园通知中提取截止待办",
    )
    modes.add_argument(
        "--guide",
        action="store_true",
        help="整理筛选后通知中的材料、办理步骤、办理入口及截止事项，并标注原文来源",
    )
    options.add_argument(
        "--format",
        choices=("terminal", "markdown"),
        default="terminal",
        help="截止待办或办事指南的输出格式，可选 terminal（终端，默认）和 markdown（Markdown）",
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
    if not (args.tasks or args.guide):
        print(format_notices(selected, target_date))
        return

    source = args.file if args.file is not None else DEFAULT_NOTICE_PATH
    try:
        source_label = str(source.relative_to(Path.cwd()))
    except ValueError:
        source_label = str(source)
    markdown = args.format == "markdown"
    if args.guide:
        guides = extract_application_guides(selected)
        output = format_application_guides(guides, target_date, source=source_label, markdown=markdown)
    else:
        tasks = extract_deadline_tasks(selected)
        output = format_deadline_tasks(tasks, target_date, source=source_label, markdown=markdown)
    print(output)


if __name__ == "__main__":
    main()
