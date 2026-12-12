"""Create a semester ICS file from a mapped timetable CSV."""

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
    parser = argparse.ArgumentParser(description="Convert a weekly timetable CSV into a semester calendar.")
    parser.add_argument("csv", type=Path, help="CSV timetable file")
    parser.add_argument("--term-start", required=True, help="First inclusive term date, YYYY-MM-DD")
    parser.add_argument("--term-end", required=True, help="Last inclusive term date, YYYY-MM-DD")
    parser.add_argument("--timezone", required=True, help="IANA timezone, such as Asia/Shanghai")
    parser.add_argument("--weeks", help="Optional global filter, such as 1-8;10-12; CSV rows still require an explicit selection.")
    parser.add_argument("--skip-date", action="append", default=[], help="Class date to exclude. Repeat as needed.")
    parser.add_argument("--output", type=Path, default=Path("class-calendar.ics"), help="ICS output path")
    parser.add_argument("--course-column", default="course")
    parser.add_argument("--weekday-column", default="weekday")
    parser.add_argument("--start-column", default="start")
    parser.add_argument("--end-column", default="end")
    parser.add_argument("--room-column", default="room")
    parser.add_argument("--weeks-column", default="teaching_weeks")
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
