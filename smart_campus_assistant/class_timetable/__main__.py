"""Preview or export a class timetable from CSV."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .timetable import build_ics, expand_timetable, find_overlaps, parse_timetable_csv


class ChineseArgumentParser(argparse.ArgumentParser):
    def format_usage(self) -> str:
        return super().format_usage().replace("usage:", "用法：", 1)

    def format_help(self) -> str:
        return (
            super().format_help()
            .replace("usage:", "用法：", 1)
            .replace("positional arguments:", "位置参数：")
            .replace("options:", "选项：")
        )

    def error(self, message: str) -> None:
        localized = (
            message.replace("the following arguments are required:", "以下参数为必填项：")
            .replace("unrecognized arguments:", "无法识别的参数：")
            .replace("expected one argument", "参数缺少取值")
            .replace("invalid choice:", "无效选项：")
        )
        self.print_usage(sys.stderr)
        self.exit(2, f"错误：{localized}\n")


def main() -> None:
    parser = ChineseArgumentParser(
        description="按学期日期展开个人课表、预览撞课，并导出手机日历 ICS 文件。", add_help=False
    )
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("csv", nargs="?", type=Path, help="课表 CSV 文件；省略时使用仓库中的虚构学期样例")
    parser.add_argument("--semester-start", default="2026-09-07", help="学期开始日期，包含当天，格式 YYYY-MM-DD")
    parser.add_argument("--semester-end", default="2026-12-18", help="学期结束日期，包含当天，格式 YYYY-MM-DD")
    parser.add_argument("--timezone", default="Asia/Shanghai", help="校区 IANA 时区，例如 Asia/Shanghai")
    parser.add_argument("--exclude", action="append", default=[], help="停课日期，可重复指定")
    parser.add_argument("--output", type=Path, default=Path("class-timetable.ics"), help="ICS 日历输出路径")
    parser.add_argument("--template", action="store_true", help="将空白 CSV 模板写入 --output 后退出")
    args = parser.parse_args()

    if args.template:
        args.output.write_text(
            "Course,Weekday,Start,End,Room,Teacher,Details URL,Teaching Weeks,Meeting ID\n", encoding="utf-8"
        )
        print(f"已将 CSV 模板写入 {args.output}")
        return

    sample = Path(__file__).with_name("sample_timetable.csv")
    source_path = args.csv or sample
    try:
        meetings = parse_timetable_csv(source_path.read_text(encoding="utf-8-sig"))
        events = expand_timetable(meetings, args.semester_start, args.semester_end, args.exclude)
        overlaps = find_overlaps(events)
        args.output.write_text(build_ics(events, args.timezone), encoding="utf-8", newline="")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"预览：{len(meetings)} 门课程、{len(events)} 个实际上课事件、{len(overlaps)} 组撞课")
    for overlap in overlaps:
        print(
            f"撞课 {overlap.first.date}：{overlap.first.start}–{overlap.first.end} {overlap.first.course} / "
            f"{overlap.second.start}–{overlap.second.end} {overlap.second.course}"
        )
    print(f"已写入 {args.output}")


if __name__ == "__main__":
    main()
