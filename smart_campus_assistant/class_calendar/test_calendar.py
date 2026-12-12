import unittest
from datetime import date

from smart_campus_assistant.class_calendar import (
    CalendarEvent,
    ClassMeeting,
    build_ics,
    expand_timetable,
    parse_timetable_csv,
)


class ClassCalendarTests(unittest.TestCase):
    def test_csv_mapping_and_row_week_selection(self):
        meetings = parse_timetable_csv(
            "Course,Day,From,Until,Classroom,Weeks\n"
            '"Lab, A",1,09:00,10:00,Room 2,"1;3-4"\n',
            {
                "course": "Course",
                "weekday": "Day",
                "start": "From",
                "end": "Until",
                "room": "Classroom",
                "teaching_weeks": "Weeks",
            },
        )
        self.assertEqual(meetings[0].course, "Lab, A")
        self.assertEqual(meetings[0].teaching_weeks, frozenset({1, 3, 4}))

    def test_csv_requires_explicit_teaching_weeks_and_accepts_weekly(self):
        row = "Course,Weekday,Start,End,Room,teaching_weeks\nMath,1,09:00,10:00,A-1,\n"
        with self.assertRaisesRegex(ValueError, "teaching weeks are required"):
            parse_timetable_csv(row)
        weekly = parse_timetable_csv(row.replace(",\n", ",Weekly\n"))
        self.assertIsNone(weekly[0].teaching_weeks)

    def test_monday_after_midweek_start_is_week_two_and_skips_apply(self):
        meeting = ClassMeeting("Seminar", 1, "09:00", "10:00", "A-101")
        events = expand_timetable(
            [meeting],
            "2026-09-02",  # Wednesday in week 1; the following Monday is week 2.
            "2026-09-23",
            teaching_weeks={2},
        )
        self.assertEqual([event.date for event in events], [date(2026, 9, 7)])
        self.assertEqual(
            expand_timetable([meeting], "2026-09-02", "2026-09-23", teaching_weeks={1}),
            [],  # Week one's Monday is before term_start and is filtered out.
        )
        self.assertEqual(
            expand_timetable(
                [meeting],
                "2026-09-02",
                "2026-09-23",
                teaching_weeks={3},
                skipped_dates={"2026-09-14"},
            ),
            [],
        )

    def test_row_and_global_teaching_week_selection_intersect(self):
        meeting = ClassMeeting("Lab", 3, "13:00", "14:00", "Lab 4", frozenset({1, 3}))
        events = expand_timetable([meeting], "2026-09-01", "2026-09-30", teaching_weeks={2, 3})
        self.assertEqual([event.date for event in events], [date(2026, 9, 16)])

    def test_ics_uses_selected_timezone_and_keeps_classroom(self):
        event = CalendarEvent(date(2026, 1, 12), "09:00", "10:15", "Calculus", "North Hall 101")
        ics = build_ics([event], "America/New_York")
        self.assertIn("DTSTART:20260112T140000Z", ics)
        self.assertIn("DTEND:20260112T151500Z", ics)
        self.assertIn("LOCATION:North Hall 101", ics)
        self.assertIn("X-WR-TIMEZONE:America/New_York", ics)


if __name__ == "__main__":
    unittest.main()
