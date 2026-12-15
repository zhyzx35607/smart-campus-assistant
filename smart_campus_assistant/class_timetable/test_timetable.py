import unittest
from datetime import date
from pathlib import Path

from .timetable import (
    CalendarEvent,
    ClassMeeting,
    build_ics,
    expand_timetable,
    find_overlaps,
    parse_timetable_csv,
    parse_week_selection,
)


class TimetableTests(unittest.TestCase):
    def test_csv_column_mapping_and_alternating_weeks(self):
        rows = 'Name,Day,From,To,Place,Weeks\n"Lab, A",Wed,09:00,10:00,B-2,Odd\n'
        meetings = parse_timetable_csv(rows, {
            "course": "Name", "weekday": "Day", "start": "From", "end": "To",
            "room": "Place", "teaching_weeks": "Weeks",
        })
        self.assertEqual(meetings[0].course, "Lab, A")
        self.assertEqual(meetings[0].week_parity, "odd")
        self.assertEqual(parse_week_selection("1-2;5"), (frozenset({1, 2, 5}), None))
        self.assertEqual(parse_week_selection("Weekly"), (None, None))
        self.assertEqual(parse_week_selection("每周"), (None, None))

    def test_csv_requires_explicit_teaching_weeks(self):
        rows = "Course,Weekday,Start,End,Room,Teaching Weeks\nMath,Monday,09:00,10:00,A-1,\n"
        with self.assertRaisesRegex(ValueError, "Teaching weeks are required"):
            parse_timetable_csv(rows)
        with self.assertRaisesRegex(ValueError, "Teaching weeks are required"):
            parse_week_selection("")

    def test_inclusive_semester_edges_and_week_parity_exclusions(self):
        meeting = ClassMeeting("Studio", 1, "09:00", "10:00", "A-1", week_parity="odd")
        events = expand_timetable(
            [meeting], "2026-09-07", "2026-09-21", excluded_dates={"2026-09-07"}
        )
        self.assertEqual([event.date for event in events], [date(2026, 9, 21)])
        self.assertEqual(expand_timetable([meeting], "2026-09-08", "2026-09-13"), [])
        with self.assertRaises(ValueError):
            expand_timetable([meeting], "2026-09-22", "2026-09-21")

    def test_original_sample_keeps_alternating_weeks_and_holiday_exclusion(self):
        source = Path(__file__).with_name("sample_timetable.csv").read_text(encoding="utf-8")
        meetings = parse_timetable_csv(source)
        events = expand_timetable(meetings, "2026-09-07", "2026-12-18", {"2026-10-05"})
        odd_lab = [event.date for event in events if event.course == "Data Structures Lab"]
        even_seminar = [event.date for event in events if event.course == "Physics Seminar"]

        self.assertEqual(len(events), 58)
        self.assertEqual(odd_lab[0], date(2026, 9, 9))
        self.assertEqual(odd_lab[-1], date(2026, 12, 16))
        self.assertEqual(even_seminar[0], date(2026, 9, 17))
        self.assertEqual(even_seminar[-1], date(2026, 12, 10))
        self.assertNotIn(date(2026, 10, 5), [event.date for event in events])

    def test_ics_preserves_local_timezone_and_daylight_transitions(self):
        events = [
            CalendarEvent(date(2026, 3, 2), "09:00", "10:00", "Seminar", "West Hall"),
            CalendarEvent(date(2026, 3, 16), "09:00", "10:00", "Seminar", "West Hall"),
        ]
        ics = build_ics(events, "America/New_York")
        self.assertIn("X-WR-TIMEZONE:America/New_York", ics)
        self.assertIn("TZID:America/New_York", ics)
        self.assertIn("DTSTART;TZID=America/New_York:20260302T090000", ics)
        self.assertIn("DTSTART;TZID=America/New_York:20260316T090000", ics)
        self.assertIn("TZOFFSETTO:-0400", ics)
        self.assertIn("LOCATION:West Hall", ics)

    def test_ics_supports_overnight_events_and_end_date_timezone_year(self):
        event = CalendarEvent(
            date(2026, 12, 31), "23:30", "01:00", "New Year's Eve", end_date=date(2027, 1, 1)
        )
        ics = build_ics([event], "America/New_York")
        self.assertIn("DTSTART;TZID=America/New_York:20261231T233000", ics)
        self.assertIn("DTEND;TZID=America/New_York:20270101T010000", ics)

    def test_ics_normalizes_crlf_bare_cr_and_lf_in_text(self):
        event = CalendarEvent(
            date(2026, 9, 7),
            "09:00",
            "10:00",
            "Seminar",
            description="CRLF line\r\nBare CR line\rBare LF line\n",
        )

        ics = build_ics([event], "Asia/Shanghai")

        self.assertIn(r"DESCRIPTION:CRLF line\nBare CR line\nBare LF line\n", ics)

    def test_overlap_detects_intersections_but_not_adjacent_classes(self):
        day = date(2026, 9, 7)
        events = [
            CalendarEvent(day, "09:00", "10:30", "Math"),
            CalendarEvent(day, "10:00", "11:00", "Physics"),
            CalendarEvent(day, "11:00", "11:30", "Writing"),
        ]
        overlaps = find_overlaps(events)
        self.assertEqual([(item.first.course, item.second.course) for item in overlaps], [("Math", "Physics")])


if __name__ == "__main__":
    unittest.main()
