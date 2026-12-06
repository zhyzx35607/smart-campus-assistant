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

    def test_csv_odd_even_weeks_expand_to_alternating_dates(self):
        meetings = parse_timetable_csv(
            "course,weekday,start,end,room,teaching_weeks\n"
            "单周课,1,09:00,10:00,A-1,odd\n"
            "双周课,1,10:00,11:00,A-2,even\n"
        )
        events = expand_timetable(meetings, "2026-09-07", "2026-09-21")
        self.assertEqual(
            [(event.date, event.course) for event in events],
            [
                (date(2026, 9, 7), "单周课"),
                (date(2026, 9, 14), "双周课"),
                (date(2026, 9, 21), "单周课"),
            ],
        )

    def test_ics_uses_selected_timezone_and_keeps_classroom(self):
        event = CalendarEvent(date(2026, 1, 12), "09:00", "10:15", "Calculus", "North Hall 101")
        ics = build_ics([event], "America/New_York")
        self.assertIn("DTSTART:20260112T140000Z", ics)
        self.assertIn("DTEND:20260112T151500Z", ics)
        self.assertIn("LOCATION:North Hall 101", ics)
        self.assertIn("X-WR-TIMEZONE:America/New_York", ics)

    def test_teacher_details_link_and_uid_survive_reordered_exports(self):
        meetings = parse_timetable_csv(
            "course,weekday,start,end,room,teacher,details_url\n"
            "高等数学,1,09:00,10:30,东区 204,张老师,https://campus.example/course/42\n"
            "大学英语,3,13:00,14:30,文科楼 12,李老师,https://campus.example/course/84\n"
        )
        events = expand_timetable(meetings, "2026-09-07", "2026-09-09")
        calendar = build_ics(events, "Asia/Shanghai")
        reordered_calendar = build_ics(list(reversed(events)), "Asia/Shanghai")

        def event_uids(value: str) -> set[str]:
            return {line for line in value.splitlines() if line.startswith("UID:")}

        self.assertIn("LOCATION:东区 204", calendar)
        self.assertIn("DESCRIPTION:教师：张老师", calendar)
        self.assertIn("URL:https://campus.example/course/42", calendar)
        self.assertEqual(event_uids(calendar), event_uids(reordered_calendar))

    def test_invalid_course_details_link_is_rejected_in_chinese(self):
        with self.assertRaisesRegex(ValueError, "必须是有效的 HTTP 或 HTTPS 链接"):
            parse_timetable_csv(
                "course,weekday,start,end,room,details_url\n数学,1,09:00,10:00,A-101,javascript:alert(1)\n"
            )


if __name__ == "__main__":
    unittest.main()
