#!/usr/bin/env python3
"""Exercise coursework creation, persistence, completion, and calendar export in the H5 app."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_app(url: str, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Vite stopped before the app became available. Run npm ci in web-h5 first.")
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, URLError):
            time.sleep(0.25)
    raise RuntimeError("Timed out waiting for the H5 app served by Vite.")


def read_calendar(path: Path, expected_local: dt.datetime, timezone_name: str) -> None:
    """Import the downloaded VEVENT fields and check the actual local deadline time."""
    with path.open(encoding="utf-8", newline="") as source:
        content = source.read()
    if "\r\n" not in content or "BEGIN:VCALENDAR" not in content:
        raise AssertionError("Downloaded file is not a CRLF-terminated iCalendar document.")

    # iCalendar content lines may be folded with CRLF followed by one space or tab.
    unfolded = content.replace("\r\n ", "").replace("\r\n\t", "")
    events = re.findall(r"BEGIN:VEVENT\r\n(.*?)END:VEVENT", unfolded, flags=re.DOTALL)
    if len(events) != 1:
        raise AssertionError(f"Expected one selected deadline event, found {len(events)}.")

    properties: dict[str, str] = {}
    for line in events[0].split("\r\n"):
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        properties[key] = value

    start = next(((key, value) for key, value in properties.items() if key.startswith("DTSTART")), None)
    if start is None:
        raise AssertionError("The selected event has no DTSTART.")
    key, value = start
    if ";TZID=" in key:
        event_timezone = key.split(";TZID=", 1)[1]
        try:
            zone = ZoneInfo(event_timezone)
        except ZoneInfoNotFoundError as error:
            raise AssertionError(f"Unknown calendar timezone: {event_timezone}") from error
        if not value.endswith("Z"):
            local_start = dt.datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=zone)
        else:
            local_start = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.UTC).astimezone(zone)
    else:
        if not value.endswith("Z"):
            raise AssertionError(f"A DTSTART without TZID must use UTC, found {key}:{value}.")
        local_start = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.UTC).astimezone(ZoneInfo(timezone_name))
    if local_start.replace(tzinfo=None) != expected_local:
        raise AssertionError(f"Calendar viewer parsed {local_start.isoformat()}, expected local deadline {expected_local.isoformat()}.")

    summary = properties.get("SUMMARY", "")
    if "SMOKE: Lab report" not in summary:
        raise AssertionError(f"Selected assignment is missing from calendar summary: {summary}")
    if not view_with_khal(path, expected_local, timezone_name):
        print(f"Calendar reader: {summary}; {local_start.isoformat()} ({timezone_name})")


def view_with_khal(path: Path, expected_local: dt.datetime, timezone_name: str) -> bool:
    """Import the downloaded file into khal and read the rendered calendar event."""
    khal = os.environ.get("KHAL_BIN") or shutil.which("khal")
    if not khal:
        return False
    viewer = path.parent / "calendar-viewer"
    calendar = viewer / "coursework"
    calendar.mkdir(parents=True, exist_ok=True)
    config = viewer / "khal.conf"
    config.write_text(
        f"""[calendars]
[[coursework]]
path = {calendar}
type = calendar

[default]
default_calendar = coursework

[locale]
local_timezone = {timezone_name}
timeformat = %H:%M
dateformat = %Y-%m-%d
datetimeformat = %Y-%m-%d %H:%M
longdatetimeformat = %Y-%m-%d %H:%M

[sqlite]
path = {viewer / 'khal.sqlite'}
""",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    for name in ("TMPDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        target = viewer / name.lower()
        target.mkdir(parents=True, exist_ok=True)
        environment[name] = str(target)
    command = [khal, "-c", str(config)]
    subprocess.run(
        [*command, "import", "--include-calendar", "coursework", "--batch", str(path)],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    rendered = subprocess.run(
        [
            *command, "list", expected_local.date().isoformat(), expected_local.date().isoformat(),
            "--include-calendar", "coursework",
        ],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    ).stdout
    if expected_local.strftime("%H:%M") not in rendered or "SMOKE: Lab report" not in rendered:
        raise AssertionError(f"Calendar viewer did not show the selected deadline at the entered local time: {rendered}")
    print("Calendar viewer import:\n" + rendered.rstrip())
    return True


NODE_SMOKE = r"""
import assert from 'node:assert/strict'
import { chromium } from '@playwright/test'

const [url, downloadDirectory] = process.argv.slice(1)
const timezone = 'America/Los_Angeles'
const browser = await chromium.launch({ headless: true })
const context = await browser.newContext({ acceptDownloads: true, timezoneId: timezone })
const page = await context.newPage()
const errors = []
page.on('pageerror', error => errors.push(error.message))

function localDateAfter(days) {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

try {
  const dueDate = localDateAfter(14)
  const dueAt = `${dueDate}T16:35`
  await page.goto(url)
  await page.locator('[data-tab="assignments"]').click()
  const form = page.locator('#assignment-form')
  const course = form.locator('[name="course"]')
  if (await course.evaluate(element => element.tagName === 'SELECT')) {
    const options = await course.locator('option').allTextContents()
    const matching = options.find(option => /BIO-110|Ecology/i.test(option))
    if (matching) await course.selectOption({ label: matching })
    else await course.selectOption({ index: 1 })
  } else {
    await page.locator('#assignment-courses option[value="计算思维"]').waitFor({ state: 'attached' })
    await course.fill('计算思维')
  }
  await form.locator('[name="title"]').fill('SMOKE: Lab report')
  await form.locator('[name="kind"]').selectOption('assignment')
  await form.locator('[name="dueAt"]').fill(dueAt)
  await form.locator('[name="estimated_minutes"]').fill('75')
  await form.locator('[name="notes"]').fill('Fictional coursework smoke entry')
  await form.locator('[name="steps"]').fill('Read the rubric\nAnalyze sample data\nEdit the report')
  await form.locator('button').click()

  const card = page.locator('[data-assignment]').filter({ hasText: 'SMOKE: Lab report' })
  await card.waitFor({ state: 'visible' })
  assert.ok((await card.innerText()).includes('计算思维'), 'existing course should be shown on the new item')
  assert.ok(await card.getAttribute('data-course-id'), 'available course records should be linked to the coursework item')
  assert.equal(await card.locator('[data-step-text]').count(), 3, 'new item should have three editable steps')
  await card.locator('[data-step-text]').nth(0).fill('Review the rubric')
  await card.locator('[data-step-text]').nth(0).press('Tab')
  await card.locator('[data-step-complete]').nth(0).check()
  assert.equal(await card.locator('[data-step-complete]').nth(0).isChecked(), true, 'first checklist step should be complete')
  await page.locator('#assignment-filter').selectOption('upcoming')
  assert.equal(await page.locator('[data-assignment]').filter({ hasText: 'SMOKE: Lab report' }).count(), 1)

  await page.reload()
  await page.locator('[data-tab="assignments"]').click()
  const persisted = page.locator('[data-assignment]').filter({ hasText: 'SMOKE: Lab report' })
  await persisted.waitFor({ state: 'visible' })
  assert.equal(await persisted.locator('[data-step-text]').nth(0).inputValue(), 'Review the rubric', 'edited checklist text should persist after reload')
  assert.equal(await persisted.locator('[data-step-complete]').nth(0).isChecked(), true, 'checklist progress should persist after reload')
  const persistedText = await persisted.innerText()
  assert.ok(persistedText.includes(`${dueDate} 16:35`), 'local deadline date and time should persist after reload')

  const selected = page.locator('[data-export-assignment]:checked')
  while (await selected.count()) await selected.first().uncheck()
  await persisted.locator('[data-export-assignment]').check()
  const downloadPromise = page.waitForEvent('download')
  await page.locator('#export-assignment-calendar').click()
  const download = await downloadPromise
  assert.match(download.suggestedFilename(), /\.ics$/)
  const calendarPath = `${downloadDirectory}/${download.suggestedFilename()}`
  await download.saveAs(calendarPath)

  const completion = persisted.locator('[data-assignment-complete]')
  if (await completion.evaluate(element => element instanceof HTMLInputElement && element.type === 'checkbox')) await completion.check()
  else await completion.click()
  await page.locator('#assignment-filter').selectOption('completed')
  const completed = page.locator('[data-assignment]').filter({ hasText: 'SMOKE: Lab report' })
  await completed.waitFor({ state: 'visible' })
  assert.ok((await completed.locator('[data-assignment-complete]').innerText()).includes('恢复为未完成'), 'completion action should expose the completed state')
  if (await completed.locator('[data-assignment-complete]').evaluate(element => element instanceof HTMLInputElement && element.type === 'checkbox')) {
    assert.equal(await completed.locator('[data-assignment-complete]').isChecked(), true, 'completion control should show completed state')
  }
  await page.reload()
  await page.locator('[data-tab="assignments"]').click()
  await page.locator('#assignment-filter').selectOption('completed')
  await page.locator('[data-assignment]').filter({ hasText: 'SMOKE: Lab report' }).waitFor({ state: 'visible' })

  assert.deepEqual(errors, [], 'app should not raise browser errors')
  process.stdout.write(JSON.stringify({ calendarPath, dueAt, timezone }) + '\n')
} finally {
  await context.close()
  await browser.close()
}
"""


def main() -> int:
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        print("Install the web dependencies first: cd web-h5 && npm ci", file=sys.stderr)
        return 2

    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="assignment-planner-smoke-", dir=ROOT) as output_directory:
        environment = os.environ.copy()
        environment["TMPDIR"] = output_directory
        server = subprocess.Popen(
            ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
            cwd=WEB,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            env=environment,
        )
        try:
            wait_for_app(url, server)
            result = subprocess.run(
                ["node", "--input-type=module", "-e", NODE_SMOKE, url, output_directory],
                cwd=WEB,
                check=True,
                text=True,
                capture_output=True,
                env=environment,
            )
            print("Browser flow: " + result.stdout.strip().splitlines()[-1])
            details = json.loads(result.stdout.strip().splitlines()[-1])
            due_at = dt.datetime.strptime(details["dueAt"], "%Y-%m-%dT%H:%M")
            read_calendar(Path(details["calendarPath"]), due_at, details["timezone"])
            print("Assignment planner real-app smoke passed.")
            return 0
        except subprocess.CalledProcessError as error:
            if error.stdout:
                print(error.stdout, file=sys.stderr, end="")
            if error.stderr:
                print(error.stderr, file=sys.stderr, end="")
            print(f"Browser smoke failed with exit status {error.returncode}.", file=sys.stderr)
            return error.returncode or 1
        except (AssertionError, OSError, RuntimeError, ValueError, ZoneInfoNotFoundError) as error:
            print(f"Assignment planner smoke failed: {error}", file=sys.stderr)
            return 1
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
