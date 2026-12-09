import unittest
from datetime import date
from pathlib import Path

from smart_campus_assistant.class_timetable.timetable import (
    expand_timetable,
    parse_timetable_csv,
)
from smart_campus_assistant.study_gap_planner import (
    StudyPlan,
    check_conflicts,
    find_free_slots,
)

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "smart_campus_assistant/class_timetable/sample_timetable.csv"


class StudyGapPlannerTest(unittest.TestCase):
    def setUp(self):
        meetings = parse_timetable_csv(SAMPLE.read_text(encoding="utf-8"))
        self.day = date(2026, 9, 7)
        self.classes = expand_timetable(meetings, self.day, self.day)

    def test_sample_timetable_exposes_gap_and_reports_course_conflict(self):
        openings = find_free_slots(self.classes, self.day, day_start="09:00", day_end="15:00")
        self.assertEqual([(slot.start, slot.end) for slot in openings], [("10:30", "13:00"), ("14:30", "15:00")])
        conflict = StudyPlan("复习微积分", self.day, "13:30", "14:00")
        conflicts = check_conflicts(conflict, self.classes)
        self.assertEqual(conflicts[0].kind, "课程")
        self.assertEqual(conflicts[0].title, "Calculus II")

    def test_existing_plan_reserves_slot_and_does_not_conflict_with_itself_on_edit(self):
        saved = StudyPlan("阅读论文", self.day, "10:30", "11:30", id="12")
        edited = StudyPlan("完成论文笔记", self.day, "11:00", "12:00", id="12")
        remaining = find_free_slots(
            self.classes,
            self.day,
            day_start="09:00",
            day_end="15:00",
            plans=[saved],
        )
        self.assertEqual(
            [(slot.start, slot.end) for slot in remaining],
            [("11:30", "13:00"), ("14:30", "15:00")],
        )
        self.assertEqual(check_conflicts(edited, self.classes, [saved]), ())


if __name__ == "__main__":
    unittest.main()
