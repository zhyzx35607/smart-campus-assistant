"""Command-line entry point: python -m smart_campus_assistant.assignment_planner."""

from __future__ import annotations

import argparse
from pathlib import Path

from .planner import load_assignments, plan_assignments, to_icalendar


def main() -> int:
    parser = argparse.ArgumentParser(description="Turn assignment deadlines into a daily study plan.")
    parser.add_argument("csv", type=Path, help="CSV with title, deadline, estimated_minutes[, completed_minutes]")
    parser.add_argument("--daily-minutes", type=int, required=True, help="available study minutes per day")
    parser.add_argument("--out", type=Path, required=True, help="write an iCalendar (.ics) plan here")
    args = parser.parse_args()

    try:
        assignments = load_assignments(args.csv)
        plan = plan_assignments(assignments, args.daily_minutes)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_icalendar(plan), encoding="utf-8", newline="")
    print(f"Daily budget: {plan.daily_minutes} minutes")
    if not plan.blocks:
        print("No work could be scheduled for the current date range.")
    for block in plan.blocks:
        print(f"{block.day.isoformat()}  {block.minutes:>3} min  {block.assignment} (due {block.deadline.isoformat()})")
    for item in plan.unscheduled:
        print(f"UNSCHEDULED  {item.minutes} min  {item.assignment} (due {item.deadline.isoformat()})")
    print(f"Calendar written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
