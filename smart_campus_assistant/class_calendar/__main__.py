"""从课程表 CSV 生成学期日历文件。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .calendar import (
    build_ics,
    expand_timetable,
    parse_timetable_csv,
    parse_week_selection,
)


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
    parser = ChineseArgumentParser(description="将每周课程表展开为学期日历，并导出为 ICS 文件。", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("csv", type=Path, help="课程表 CSV 文件")
    parser.add_argument("--term-start", required=True, help="学期首日，格式 YYYY-MM-DD")
    parser.add_argument("--term-end", required=True, help="学期末日，格式 YYYY-MM-DD")
    parser.add_argument("--timezone", required=True, help="校区 IANA 时区，例如 Asia/Shanghai")
    parser.add_argument("--weeks", help="要导出的教学周，例如 1-8;10-12、odd 或 even，省略时导出全部周次")
    parser.add_argument("--skip-date", action="append", default=[], help="不排课的日期，可重复指定")
    parser.add_argument("--output", type=Path, default=Path("class-calendar.ics"), help="ICS 输出文件路径")
    parser.add_argument("--course-column", default="course", help="课程名称所在列，默认 course")
    parser.add_argument("--weekday-column", default="weekday", help="星期所在列，默认 weekday")
    parser.add_argument("--start-column", default="start", help="开始时间所在列，默认 start")
    parser.add_argument("--end-column", default="end", help="结束时间所在列，默认 end")
    parser.add_argument("--room-column", default="room", help="教室所在列，默认 room")
    parser.add_argument("--weeks-column", default="teaching_weeks", help="教学周所在列，默认 teaching_weeks")
    parser.add_argument("--teacher-column", default="teacher", help="教师所在列，默认 teacher")
    parser.add_argument("--details-url-column", default="details_url", help="课程详情链接所在列，默认 details_url")
    args = parser.parse_args()

    columns = {
        "course": args.course_column,
        "weekday": args.weekday_column,
        "start": args.start_column,
        "end": args.end_column,
        "room": args.room_column,
        "teaching_weeks": args.weeks_column,
        "teacher": args.teacher_column,
        "details_url": args.details_url_column,
    }
    try:
        meetings = parse_timetable_csv(args.csv.read_text(encoding="utf-8-sig"), columns)
        selected_weeks, week_parity = parse_week_selection(args.weeks) if args.weeks else (None, None)
        events = expand_timetable(
            meetings,
            args.term_start,
            args.term_end,
            teaching_weeks=selected_weeks,
            skipped_dates=args.skip_date,
            week_parity=week_parity,
        )
        args.output.write_text(build_ics(events, args.timezone), encoding="utf-8", newline="")
    except OSError as error:
        parser.error(f"无法读取课程表或写入日历文件：{error}")
    except (ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"已生成 {len(events)} 个课程事件：{args.output}")


if __name__ == "__main__":
    main()
