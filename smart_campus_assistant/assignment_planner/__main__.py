"""Command-line entry point: python -m smart_campus_assistant.assignment_planner."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from .planner import (
    add_assignment,
    assignments_to_icalendar,
    default_store_path,
    filter_assignments,
    load_assignments,
    load_personal_assignments,
    plan_assignments,
    save_personal_assignments,
    to_icalendar,
    update_assignment,
)


class ChineseHelpFormatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix="用法：")


def main() -> int:
    arguments = sys.argv[1:]
    if arguments and arguments[0] in {"add", "list", "edit", "status", "done", "export"}:
        return _personal_main(arguments)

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


def _personal_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="记录课程作业、维护完成状态，并导出截止提醒日历。",
        formatter_class=ChineseHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="添加课程作业")
    add.add_argument("--title", required=True, help="作业名称")
    add.add_argument("--course", required=True, help="课程名称")
    add.add_argument("--deadline", required=True, help="截止日期（YYYY-MM-DD）")
    add.add_argument("--estimated-minutes", type=int, default=60, help="预计用时，默认 60 分钟")
    add.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    listing = commands.add_parser("list", help="查看待完成作业，可按课程筛选")
    listing.add_argument("--course", help="只显示指定课程")
    listing.add_argument("--all", action="store_true", help="同时显示已完成作业")
    listing.add_argument(
        "--upcoming",
        nargs="?",
        const=7,
        type=int,
        metavar="天数",
        help="只显示今天至未来指定天数内截止的作业，默认 7 天",
    )
    listing.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    edit = commands.add_parser("edit", help="编辑作业信息")
    edit.add_argument("assignment_id", help="作业编号")
    edit.add_argument("--title", help="新名称")
    edit.add_argument("--course", help="新课程名称")
    edit.add_argument("--deadline", help="新截止日期（YYYY-MM-DD）")
    edit.add_argument("--estimated-minutes", type=int, help="新的预计用时")
    edit.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    status = commands.add_parser("status", help="切换作业完成状态")
    status.add_argument("assignment_id", help="作业编号")
    state = status.add_mutually_exclusive_group(required=True)
    state.add_argument("--complete", action="store_true", help="标记为已完成")
    state.add_argument("--pending", action="store_true", help="标记为待完成")
    status.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    done = commands.add_parser("done", help="将作业标记为已完成")
    done.add_argument("assignment_id", help="作业编号")
    done.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    export = commands.add_parser("export", help="导出作业截止提醒日历")
    export.add_argument("--out", type=Path, required=True, help="日历文件路径（.ics）")
    export.add_argument("--course", help="只导出指定课程")
    export.add_argument("--include-completed", action="store_true", help="也导出已完成作业")
    export.add_argument("--store", type=Path, default=default_store_path(), help="个人数据文件路径")

    args = parser.parse_args(argv)
    try:
        assignments = load_personal_assignments(args.store)
        if args.command == "add":
            item = add_assignment(
                assignments, args.title, args.course, date.fromisoformat(args.deadline), args.estimated_minutes
            )
            save_personal_assignments(args.store, assignments)
            print(f"已添加：{item.title}（{item.course}，编号：{item.assignment_id}）")
        elif args.command == "list":
            if args.upcoming is not None and args.upcoming < 0:
                parser.error("近期筛选天数不能小于 0")
            selected = filter_assignments(assignments, args.course)
            if not args.all:
                selected = [item for item in selected if not item.completed]
            if args.upcoming is not None:
                today = date.today()
                last_day = today + timedelta(days=args.upcoming)
                selected = [item for item in selected if today <= item.deadline <= last_day]
            for item in selected:
                state_text = "已完成" if item.completed else "待完成"
                due_text = item.deadline.isoformat()
                if args.upcoming is not None:
                    days_left = (item.deadline - today).days
                    due_text += "（今日截止）" if days_left == 0 else f"（剩余 {days_left} 天）"
                print(f"{due_text}  {item.course or '未填写课程'}  {item.title}  {state_text}  [{item.assignment_id}]")
            if not selected:
                print("没有符合条件的作业。")
        elif args.command == "edit":
            changes = {
                key: value for key, value in {
                    "title": args.title,
                    "course": args.course,
                    "deadline": date.fromisoformat(args.deadline) if args.deadline else None,
                    "estimated_minutes": args.estimated_minutes,
                }.items() if value is not None
            }
            if not changes:
                parser.error("编辑时至少提供一个新值")
            item = update_assignment(assignments, args.assignment_id, **changes)
            save_personal_assignments(args.store, assignments)
            print(f"已更新：{item.title}")
        elif args.command == "status":
            item = update_assignment(assignments, args.assignment_id, completed=args.complete)
            save_personal_assignments(args.store, assignments)
            print(f"{item.title}：{'已完成' if item.completed else '待完成'}")
        elif args.command == "done":
            item = update_assignment(assignments, args.assignment_id, completed=True)
            save_personal_assignments(args.store, assignments)
            print(f"{item.title}：已完成")
        elif args.command == "export":
            selected = filter_assignments(assignments, args.course)
            if not args.include_completed:
                selected = [item for item in selected if not item.completed]
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(assignments_to_icalendar(selected), encoding="utf-8", newline="")
            print(f"已导出 {len(selected)} 项作业：{args.out}")
    except (OSError, OverflowError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
