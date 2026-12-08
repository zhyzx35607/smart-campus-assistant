"""Preview or export a class timetable from CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

from .timetable import build_ics, expand_timetable, find_overlaps, parse_timetable_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand a class timetable CSV into semester events and an ICS calendar.")
    parser.add_argument("csv", nargs="?", type=Path, help="CSV timetable; defaults to the included semester example")
    parser.add_argument("--semester-start", default="2026-09-07", help="First inclusive date (YYYY-MM-DD)")
    parser.add_argument("--semester-end", default="2026-12-18", help="Last inclusive date (YYYY-MM-DD)")
    parser.add_argument("--timezone", default="Asia/Shanghai", help="IANA timezone, such as Asia/Shanghai")
    parser.add_argument("--exclude", action="append", default=[], help="Excluded class date; may be repeated")
    parser.add_argument("--output", type=Path, default=Path("class-timetable.ics"), help="ICS output path")
    parser.add_argument("--template", action="store_true", help="Write a blank CSV template to --output and exit")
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
