"""Command-line entry point: python -m smart_campus_assistant.assignment_planner."""

from __future__ import annotations

import argparse
from pathlib import Path

from .planner import load_assignments, plan_assignments, to_icalendar


class ChineseHelpFormatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix="用法：")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="按作业截止日期安排每天的学习计划。",
        formatter_class=ChineseHelpFormatter,
        add_help=False,
    )
    arguments = parser.add_argument_group("参数")
    arguments.add_argument("-h", "--help", action="help", help="显示帮助并退出")
    arguments.add_argument(
        "csv", type=Path, metavar="作业文件",
        help="包含 title、deadline、estimated_minutes 和可选 completed_minutes 列的 CSV 文件",
    )
    arguments.add_argument(
        "--daily-minutes", type=int, required=True, metavar="分钟数", help="每天可用于学习的分钟数",
    )
    arguments.add_argument("--out", type=Path, required=True, metavar="日历文件", help="学习计划的 iCalendar（.ics）输出路径")
    args = parser.parse_args()

    try:
        assignments = load_assignments(args.csv)
        plan = plan_assignments(assignments, args.daily_minutes)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_icalendar(plan), encoding="utf-8", newline="")
    print(f"每日可用时间：{plan.daily_minutes} 分钟")
    if not plan.blocks:
        print("当前日期范围内没有可安排的作业。")
    for block in plan.blocks:
        print(f"{block.day.isoformat()}  {block.minutes:>3} 分钟  {block.assignment}（截止日期：{block.deadline.isoformat()}）")
    for item in plan.unscheduled:
        print(f"未安排  {item.minutes} 分钟  {item.assignment}（截止日期：{item.deadline.isoformat()}）")
    print(f"日历已写入：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
