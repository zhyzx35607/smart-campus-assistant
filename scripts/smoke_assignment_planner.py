#!/usr/bin/env python3
"""Run the assignment planner CLI through a complete persisted workflow."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-m", "smart_campus_assistant.assignment_planner"]


def run_cli(*arguments: str, store: Path) -> str:
    """Run one CLI command against the supplied temporary assignment store."""
    result = subprocess.run(
        [*COMMAND, *arguments, "--store", str(store)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def main() -> int:
    title = "SMOKE: data structures lab"
    course = "Data Structures"
    deadline = (datetime.now(UTC).date() + timedelta(days=7)).isoformat()

    try:
        with tempfile.TemporaryDirectory(prefix="assignment-planner-smoke-") as directory:
            store = Path(directory) / "assignments.json"

            empty = run_cli("list", store=store)
            if empty != "没有符合条件的作业。":
                raise AssertionError(f"empty list output was unexpected: {empty}")

            added = run_cli(
                "add",
                "--title",
                title,
                "--course",
                course,
                "--deadline",
                deadline,
                "--estimated-minutes",
                "90",
                store=store,
            )
            match = re.search(r"编号：([^）)]+)", added)
            if match is None:
                raise AssertionError(f"add output did not include an assignment id: {added}")
            assignment_id = match.group(1)

            pending = run_cli("list", "--course", course, "--upcoming", "7", store=store)
            expected_pending = (title, course, "待完成", assignment_id)
            if not all(value in pending for value in expected_pending):
                raise AssertionError(f"filtered upcoming list did not show the new pending assignment: {pending}")

            no_course_match = run_cli("list", "--course", "Unmatched course", store=store)
            if no_course_match != "没有符合条件的作业。":
                raise AssertionError(f"course-filtered empty list output was unexpected: {no_course_match}")

            completed = run_cli("status", assignment_id, "--complete", store=store)
            if f"{title}：已完成" not in completed:
                raise AssertionError(f"status output did not confirm completion: {completed}")

            done = run_cli("done", assignment_id, store=store)
            if f"{title}：已完成" not in done:
                raise AssertionError(f"done output did not confirm completion: {done}")

            all_assignments = run_cli("list", "--all", store=store)
            expected_completed = (title, course, "已完成", assignment_id)
            if not all(value in all_assignments for value in expected_completed):
                raise AssertionError(f"list --all output did not show the completed assignment: {all_assignments}")

            pending_after_completion = run_cli("list", store=store)
            if pending_after_completion != "没有符合条件的作业。":
                raise AssertionError(f"default list showed a completed assignment: {pending_after_completion}")

            if not store.is_file():
                raise AssertionError("CLI did not persist the temporary assignment store")
            print("Assignment planner CLI smoke passed.")
            print(f"  added: {added}")
            print(f"  completed: {completed}")
            print(f"  done: {done}")
            print(f"  persisted: {all_assignments}")
            return 0
    except (AssertionError, OSError, subprocess.CalledProcessError) as error:
        if isinstance(error, subprocess.CalledProcessError):
            details = error.stderr.strip() or error.stdout.strip()
            print(f"Assignment planner CLI smoke failed: {details}", file=sys.stderr)
            return error.returncode or 1
        print(f"Assignment planner CLI smoke failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
