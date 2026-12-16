"""根据 CSV 课程表生成学期 ICS 日历。"""

from __future__ import annotations

import argparse
from pathlib import Path

from .calendar import (
    build_ics,
    expand_timetable,
    parse_teaching_weeks,
    parse_timetable_csv,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="将每周重复的 CSV 课程表展开为学期日程，并导出 ICS 日历。",
        epilog=(
            "示例：\n"
            "  python -m smart_campus_assistant.class_calendar timetable.csv --term-start 2026-09-07 --term-end 2026-12-18 --timezone Asia/Shanghai --weeks '1-8;10-12' --skip-date 2026-10-05 --output class-calendar.ics\n\n"
            "CSV 默认列名为 course、weekday、start、end、room、teaching_weeks；星期使用 1–7（周一为 1），"
            "时间使用 24 小时制 HH:MM。每行都须明确填写教学周（如 Weekly 或 1-4;7）。"
            "学期日期和课程时间须以来源数据为准，程序不会推测或补填缺失信息。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("csv", type=Path, help="课表 CSV 文件")
    parser.add_argument("--term-start", required=True, help="学期首日（含），格式 YYYY-MM-DD")
    parser.add_argument("--term-end", required=True, help="学期末日（含），格式 YYYY-MM-DD")
    parser.add_argument("--timezone", required=True, help="日历时区（IANA 标识符），例如 Asia/Shanghai")
    parser.add_argument("--weeks", help="可选的教学周筛选条件，例如 1-8;10-12；CSV 每行仍须填写教学周")
    parser.add_argument("--skip-date", action="append", default=[], help="不生成课程事件的日期（YYYY-MM-DD）；可重复指定")
    parser.add_argument("--output", type=Path, default=Path("class-calendar.ics"), help="ICS 日历文件的输出路径")
    parser.add_argument("--course-column", default="course", help="课程名称对应的 CSV 列名（默认：course）")
    parser.add_argument("--weekday-column", default="weekday", help="星期对应的 CSV 列名（默认：weekday）")
    parser.add_argument("--start-column", default="start", help="开始时间对应的 CSV 列名（默认：start）")
    parser.add_argument("--end-column", default="end", help="结束时间对应的 CSV 列名（默认：end）")
    parser.add_argument("--room-column", default="room", help="上课地点对应的 CSV 列名（默认：room）")
    parser.add_argument("--weeks-column", default="teaching_weeks", help="教学周对应的 CSV 列名（默认：teaching_weeks）")
    args = parser.parse_args()

    columns = {
        "course": args.course_column,
        "weekday": args.weekday_column,
        "start": args.start_column,
        "end": args.end_column,
        "room": args.room_column,
        "teaching_weeks": args.weeks_column,
    }
    try:
        meetings = parse_timetable_csv(args.csv.read_text(encoding="utf-8-sig"), columns)
        events = expand_timetable(
            meetings,
            args.term_start,
            args.term_end,
            teaching_weeks=parse_teaching_weeks(args.weeks) if args.weeks else None,
            skipped_dates=args.skip_date,
        )
        args.output.write_text(build_ics(events, args.timezone), encoding="utf-8", newline="")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Wrote {len(events)} events to {args.output}")


if __name__ == "__main__":
    main()
