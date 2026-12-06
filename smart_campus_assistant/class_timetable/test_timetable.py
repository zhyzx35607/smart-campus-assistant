import unittest
from dataclasses import replace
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

    def test_derived_meeting_ids_do_not_depend_on_csv_row_order(self):
        first = parse_timetable_csv(
            "Course,Weekday,Start,End,Room\nA,1,09:00,10:00,North 1\nB,2,11:00,12:00,West 2\n"
        )
        reordered = parse_timetable_csv(
            "Course,Weekday,Start,End,Room\nB,2,11:00,12:00,West 2\nA,1,09:00,10:00,North 1\n"
        )
        self.assertEqual(
            {meeting.course: meeting.meeting_id for meeting in first},
            {meeting.course: meeting.meeting_id for meeting in reordered},
        )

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
        odd_lab = [event.date for event in events if event.course == "数据结构实验"]
        even_seminar = [event.date for event in events if event.course == "物理研讨"]

        self.assertEqual(len(events), 59)
        self.assertEqual(odd_lab[0], date(2026, 9, 9))
        self.assertEqual(odd_lab[-1], date(2026, 12, 16))
        self.assertEqual(even_seminar[0], date(2026, 9, 17))
        self.assertEqual(even_seminar[-1], date(2026, 12, 10))
        self.assertNotIn(date(2026, 10, 5), [event.date for event in events])
        overlaps = find_overlaps(events)
        self.assertEqual(len(overlaps), 1)
        self.assertEqual(overlaps[0].first.date, date(2026, 9, 21))
        self.assertEqual((overlaps[0].first.course, overlaps[0].second.course), ("程序设计导论", "新生实验室说明会"))
        exported = build_ics(events, "Asia/Shanghai")
        self.assertIn("DESCRIPTION:教师：李老师", exported)
        self.assertIn("LOCATION:北楼204", exported)
        self.assertIn("URL:https://courses.nebula.example/cs101", exported)
        self.assertEqual(
            sorted(line for line in exported.splitlines() if line.startswith("UID:")),
            sorted(line for line in build_ics(list(reversed(events)), "Asia/Shanghai").splitlines() if line.startswith("UID:")),
        )

    def test_event_identifier_survives_details_changes(self):
        event = CalendarEvent(
            date(2026, 9, 7), "09:00", "10:00", "程序设计导论", "北楼204", "李老师", "https://course.example/1", "cs101"
        )
        edited = replace(event, room="北楼205", teacher="王老师")
        first_uid = next(line for line in build_ics([event], "Asia/Shanghai").splitlines() if line.startswith("UID:"))
        edited_uid = next(line for line in build_ics([edited], "Asia/Shanghai").splitlines() if line.startswith("UID:"))
        self.assertEqual(first_uid, edited_uid)

    def test_ics_preserves_local_timezone_and_daylight_transitions(self):
        events = [
            CalendarEvent(date(2026, 3, 2), "09:00", "10:00", "Seminar", "West Hall"),
            CalendarEvent(date(2026, 3, 16), "09:00", "10:00", "Seminar", "West Hall"),
        ]
        ics = build_ics(events, "America/New_York")
        self.assertIn("TZID:America/New_York", ics)
        self.assertIn("DTSTART;TZID=America/New_York:20260302T090000", ics)
        self.assertIn("DTSTART;TZID=America/New_York:20260316T090000", ics)
        self.assertIn("TZOFFSETTO:-0400", ics)
        self.assertIn("LOCATION:West Hall", ics)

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
