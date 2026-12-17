import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from smart_campus_assistant.assignment_planner import (
    Assignment,
    load_assignments,
    load_personal_assignments,
    plan_assignments,
    save_personal_assignments,
    to_icalendar,
)
from smart_campus_assistant.assignment_planner.__main__ import main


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
        self.assertIn("SUMMARY:学习：Essay\\, part one（30 分钟）", calendar)
        self.assertEqual(calendar.count("BEGIN:VEVENT"), 1)

    def test_personal_store_assigns_a_stable_id_to_legacy_assignments(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / "assignments.json"
            legacy = Assignment("Legacy task", date(2027, 1, 2), 30)

            save_personal_assignments(store, [legacy])
            first_payload = json.loads(store.read_text(encoding="utf-8"))
            save_personal_assignments(store, load_personal_assignments(store))
            second_payload = json.loads(store.read_text(encoding="utf-8"))

        self.assertTrue(first_payload[0]["assignment_id"])
        self.assertEqual(first_payload[0]["assignment_id"], second_payload[0]["assignment_id"])

    def test_done_hides_assignment_from_default_list_and_persists_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / "assignments.json"
            self._run_cli(
                "add",
                "--title",
                "Finish report",
                "--course",
                "Writing",
                "--deadline",
                (date.today() + timedelta(days=2)).isoformat(),
                "--store",
                str(store),
            )
            assignment_id = load_personal_assignments(store)[0].assignment_id

            status, output = self._run_cli("done", assignment_id, "--store", str(store))
            self.assertEqual(status, 0)
            self.assertIn("Finish report：已完成", output)

            status, output = self._run_cli("list", "--store", str(store))
            self.assertEqual(status, 0)
            self.assertIn("没有符合条件的作业。", output)
            status, output = self._run_cli("list", "--all", "--store", str(store))
            self.assertEqual(status, 0)
            self.assertIn("Finish report", output)
            self.assertIn("已完成", output)
            self.assertTrue(load_personal_assignments(store)[0].completed)

    def test_upcoming_filter_includes_today_and_upper_bound(self):
        today = date.today()
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / "assignments.json"
            for title, offset in (
                ("Due yesterday", -1),
                ("Due today", 0),
                ("Due in seven days", 7),
                ("Due in eight days", 8),
            ):
                self._run_cli(
                    "add",
                    "--title",
                    title,
                    "--course",
                    "Planning",
                    "--deadline",
                    (today + timedelta(days=offset)).isoformat(),
                    "--store",
                    str(store),
                )

            status, output = self._run_cli("list", "--upcoming", "--store", str(store))
            self.assertEqual(status, 0)
            self.assertIn("Due today", output)
            self.assertIn("Due in seven days", output)
            self.assertNotIn("Due yesterday", output)
            self.assertNotIn("Due in eight days", output)

            status, output = self._run_cli("list", "--upcoming", "0", "--store", str(store))
            self.assertEqual(status, 0)
            self.assertIn("Due today", output)
            self.assertNotIn("Due in seven days", output)

    def test_upcoming_filter_rejects_negative_days(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / "assignments.json"
            output = io.StringIO()
            with patch.object(sys, "argv", ["assignment-planner", "list", "--upcoming", "-1", "--store", str(store)]), redirect_stderr(output), self.assertRaises(SystemExit) as error:
                main()

        self.assertEqual(error.exception.code, 2)
        self.assertIn("近期筛选天数不能小于 0", output.getvalue())

    @staticmethod
    def _run_cli(*arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with patch.object(sys, "argv", ["assignment-planner", *arguments]), redirect_stdout(output):
            return main(), output.getvalue()


if __name__ == "__main__":
    unittest.main()
