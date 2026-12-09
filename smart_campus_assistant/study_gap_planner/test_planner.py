import tempfile
import unittest
from datetime import date
from pathlib import Path

from smart_campus_assistant.class_timetable.timetable import (
    expand_timetable,
    parse_timetable_csv,
)
from smart_campus_assistant.study_gap_planner import (
    StudyPlan,
    find_free_slots,
    load_plans,
    save_plan,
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
        with tempfile.TemporaryDirectory() as directory:
            result = save_plan(Path(directory) / "plans.json", conflict, self.classes)
            self.assertTrue(result.has_conflicts)
            self.assertEqual(result.conflicts[0].kind, "课程")
            self.assertEqual(result.conflicts[0].title, "Calculus II")

    def test_save_edit_and_reload_study_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plans.json"
            first = StudyPlan("阅读论文", self.day, "10:30", "11:30")
            save_plan(path, first, self.classes)
            edited = StudyPlan("完成论文笔记", self.day, "11:00", "12:00", id=first.id)
            result = save_plan(path, edited, self.classes)
            self.assertFalse(result.has_conflicts)
            self.assertEqual(load_plans(path), [edited])
            remaining = find_free_slots(self.classes, self.day, day_start="09:00", day_end="15:00", plans=load_plans(path))
            self.assertEqual(
                [(slot.start, slot.end) for slot in remaining],
                [("10:30", "11:00"), ("12:00", "13:00"), ("14:30", "15:00")],
            )


if __name__ == "__main__":
    unittest.main()
