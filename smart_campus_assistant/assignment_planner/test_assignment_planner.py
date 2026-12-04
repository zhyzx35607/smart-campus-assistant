import tempfile
import unittest
from datetime import date
from pathlib import Path

from smart_campus_assistant.assignment_planner import (
    Assignment,
    load_assignments,
    plan_assignments,
    to_icalendar,
)


class AssignmentPlannerTests(unittest.TestCase):
    def test_deadline_order_budget_and_visible_unscheduled_work(self):
        plan = plan_assignments(
            [
                Assignment("Later essay", date(2027, 1, 4), 120),
                Assignment("Quiz", date(2027, 1, 2), 90),
                Assignment("Lab", date(2027, 1, 2), 60),
            ],
            daily_minutes=60,
            start=date(2027, 1, 1),
        )
        self.assertEqual(plan.blocks[0].assignment, "Lab")
        self.assertTrue(all(total <= 60 for total in plan.daily_totals.values()))
        self.assertEqual([(work.assignment, work.minutes) for work in plan.unscheduled], [("Quiz", 30)])

    def test_completed_work_is_not_planned_and_csv_accepts_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "assignments.csv"
            csv_path.write_text(
                "title,deadline,estimated_minutes,completed_minutes\nReading,2027-01-02,90,60\n",
                encoding="utf-8",
            )
            assignments = load_assignments(csv_path)
        plan = plan_assignments(assignments, 90, date(2027, 1, 1))
        self.assertEqual([(block.assignment, block.minutes) for block in plan.blocks], [("Reading", 30)])

    def test_calendar_exports_planned_blocks_as_date_reminders(self):
        plan = plan_assignments([Assignment("Essay, part one", date(2027, 1, 2), 30)], 90, date(2027, 1, 1))
        calendar = to_icalendar(plan)
        self.assertIn("BEGIN:VCALENDAR\r\n", calendar)
        self.assertIn("DTSTART;VALUE=DATE:20270101", calendar)
        self.assertIn("SUMMARY:Study: Essay\\, part one (30 min)", calendar)
        self.assertEqual(calendar.count("BEGIN:VEVENT"), 1)


if __name__ == "__main__":
    unittest.main()
