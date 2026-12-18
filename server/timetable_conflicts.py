"""Detect overlaps between expanded meetings in a course calendar."""

from datetime import date

from smart_campus_assistant.course_calendar_export import expand_course_events


def find_timetable_conflicts(calendar) -> list[dict]:
    """Return every overlapping pair of course events in a calendar."""
    return analyze_timetable_conflicts(calendar)[1]


def analyze_timetable_conflicts(
    calendar,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[int, list[dict]]:
    """Return the event count and overlapping pairs within an optional date range."""
    if calendar is None:
        return 0, []

    semester = calendar["semester"]
    events = expand_course_events(
        calendar["courses"],
        semester["start"],
        semester["end"],
        calendar.get("adjustments", []),
    )
    if start_date is not None:
        events = [event for event in events if event.date >= start_date]
    if end_date is not None:
        events = [event for event in events if event.date <= end_date]

    conflicts = []
    events_by_date = {}
    for event in events:
        events_by_date.setdefault(event.date, []).append(event)

    for event_date, day_events in events_by_date.items():
        for index, first in enumerate(day_events):
            for second in day_events[index + 1 :]:
                if first.start >= second.end or second.start >= first.end:
                    continue

                courses = sorted(
                    (
                        {
                            "title": event.course,
                            "start": event.start,
                            "end": event.end,
                            "location": event.room,
                        }
                        for event in (first, second)
                    ),
                    key=lambda course: (
                        course["start"],
                        course["end"],
                        course["title"],
                        course["location"],
                    ),
                )
                conflicts.append({
                    "date": event_date.isoformat(),
                    "weekday": event_date.isoweekday(),
                    "overlap_start": max(first.start, second.start),
                    "overlap_end": min(first.end, second.end),
                    "courses": courses,
                })

    conflicts.sort(
        key=lambda conflict: (
            conflict["date"],
            conflict["overlap_start"],
            conflict["overlap_end"],
            tuple(
                (
                    course["start"],
                    course["end"],
                    course["title"],
                    course["location"],
                )
                for course in conflict["courses"]
            ),
        )
    )
    return len(events), conflicts
