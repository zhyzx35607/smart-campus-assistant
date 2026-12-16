"""预览或导出 CSV 课程表。"""

from __future__ import annotations

import argparse
from pathlib import Path

from .timetable import build_ics, expand_timetable, find_overlaps, parse_timetable_csv


def main() -> None:
    parser = argparse.ArgumentParser(
        description="将 CSV 课程表按学期日期展开，检查课程时间冲突，并生成 ICS 日历。",
        epilog=(
            "示例：\n"
            "  python -m smart_campus_assistant.class_timetable  # 使用内置示例课程表和默认学期日期\n"
            "  python -m smart_campus_assistant.class_timetable timetable.csv --semester-start 2026-09-07 --semester-end 2026-12-18 --timezone Asia/Shanghai --exclude 2026-10-05 --output class-timetable.ics\n"
            "  python -m smart_campus_assistant.class_timetable --template --output timetable-template.csv\n\n"
            "CSV 须包含 Course、Weekday、Start、End、Room、Teaching Weeks 列；每行须明确填写教学周（如 Weekly、1-4;7、Odd 或 Even）。"
            "未提供的课程时间或教学周不会自动推测或补填，请先核实并补齐来源数据。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("csv", nargs="?", type=Path, help="课表 CSV 文件；省略时使用内置学期示例")
    parser.add_argument(
        "--semester-start", default="2026-09-07",
        help="学期首日（含），格式 YYYY-MM-DD；默认值：2026-09-07",
    )
    parser.add_argument(
        "--semester-end", default="2026-12-18",
        help="学期末日（含），格式 YYYY-MM-DD；默认值：2026-12-18",
    )
    parser.add_argument("--timezone", default="Asia/Shanghai", help="日历时区（IANA 标识符），默认 Asia/Shanghai")
    parser.add_argument("--exclude", action="append", default=[], help="不生成课程事件的日期（YYYY-MM-DD）；可重复指定")
    parser.add_argument("--output", type=Path, default=Path("class-timetable.ics"), help="ICS 日历文件的输出路径")
    parser.add_argument("--template", action="store_true", help="将空白 CSV 表头写入 --output，然后退出")
    args = parser.parse_args()

    if args.template:
        args.output.write_text("Course,Weekday,Start,End,Room,Teaching Weeks\n", encoding="utf-8")
        print(f"Wrote CSV template to {args.output}")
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
    print(f"Preview: {len(meetings)} classes, {len(events)} dated events, {len(overlaps)} overlaps")
    for overlap in overlaps:
        print(f"Overlap {overlap.first.date}: {overlap.first.course} / {overlap.second.course}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
