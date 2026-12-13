#!/usr/bin/env python3
"""Exercise coursework calendar exports through the real browser and API."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, date, datetime, time as day_time, timedelta
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

try:
    from icalendar import Calendar
except ImportError as error:
    raise SystemExit(
        "Install calendar smoke dependencies with: "
        "python -m pip install -r scripts/requirements-course-calendar-smoke.txt"
    ) from error

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"

NODE_SMOKE = r"""
import assert from 'node:assert/strict'
import { chromium } from '@playwright/test'

const [apiUrl, webUrl, singleOutput, selectedOutput, expectationJson] = process.argv.slice(1)
const expected = JSON.parse(expectationJson)
let browser
let context

async function createCoursework(page, item) {
  const form = page.locator('#coursework-form')
  await form.locator('[name="course"]').selectOption({ label: item.course })
  await form.locator('[name="title"]').fill(item.title)
  await form.locator('[name="due_at"]').fill(item.dueAt)
  await form.locator('[name="notes"]').fill(`Calendar smoke: ${item.title}`)

  const responsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/coursework',
    { timeout: 30_000 },
  )
  const [, response] = await Promise.all([
    form.locator('#coursework-save').click(),
    responsePromise,
  ])
  if (!response.ok()) {
    const problem = await response.json().catch(() => null)
    throw new Error(`Creating ${item.title} failed with HTTP ${response.status()}: ${problem?.detail ?? ''}`)
  }
  const result = await response.json()
  const id = result?.item?.id
  assert.ok(id !== undefined && id !== null, `Create response for ${item.title} did not include an ID`)
  await page.locator(`#coursework-groups [data-coursework="${id}"]`).waitFor({ state: 'visible' })
  return id
}

async function exportCoursework(page, button, output, expectedIds) {
  const responsePromise = page.waitForResponse(response =>
    response.request().method() === 'GET' && new URL(response.url()).pathname === '/api/coursework/export',
    { timeout: 30_000 },
  )
  const downloadPromise = page.waitForEvent('download', { timeout: 30_000 })
  await button.click()
  const [response, download] = await Promise.all([responsePromise, downloadPromise])
  if (!response.ok()) throw new Error(`Calendar export failed with HTTP ${response.status()}`)
  assert.match(response.headers()['content-type'] ?? '', /^text\/calendar(?:;|$)/i)
  const requestUrl = new URL(response.url())
  assert.equal(requestUrl.searchParams.get('student_id'), 'demo-001')
  assert.equal(requestUrl.searchParams.get('include_completed'), 'false')
  assert.equal(requestUrl.searchParams.get('reminder_minutes'), '60')
  assert.equal(requestUrl.searchParams.get('course'), null)
  const actualIds = requestUrl.searchParams.getAll('item_ids').flatMap(value => value.split(',')).sort()
  assert.deepEqual(actualIds, expectedIds.map(String).sort())
  assert.equal(download.suggestedFilename(), 'coursework-deadlines.ics')
  await download.saveAs(output)
}

try {
  browser = await chromium.launch({
    headless: true,
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
  })
  context = await browser.newContext({ timezoneId: 'Etc/GMT', acceptDownloads: true })
  const page = await context.newPage()
  page.setDefaultTimeout(30_000)
  const browserErrors = []
  page.on('pageerror', error => browserErrors.push(`pageerror: ${error.message}`))
  page.on('console', message => {
    if (message.type() === 'error') {
      const location = message.location()
      browserErrors.push(`console.error: ${message.text()} (${location.url}:${location.lineNumber}:${location.columnNumber})`)
    }
  })
  page.on('response', response => {
    if (response.status() >= 400) browserErrors.push(`HTTP ${response.status()}: ${response.url()}`)
  })

  await page.goto(webUrl)
  await page.locator('#home-coursework [data-open-coursework]').click()
  await page.locator('#coursework').waitFor({ state: 'visible' })
  await page.waitForFunction(() => {
    const select = document.querySelector('#coursework-form [name="course"]')
    if (!(select instanceof HTMLSelectElement)) return false
    const labels = Array.from(select.options, option => option.textContent?.trim())
    return labels.includes('数据素养') && labels.includes('星图设计')
  })

  const singleId = await createCoursework(page, expected.single)
  const selectedDataId = await createCoursework(page, expected.selectedData)
  const selectedStarId = await createCoursework(page, expected.selectedStar)
  const unselectedId = await createCoursework(page, expected.unselected)

  await page.locator('nav [data-tab="chat"]').click()
  const singleCard = page.locator(`#home-coursework-list [data-coursework="${singleId}"]`)
  await singleCard.locator('[data-coursework-home-detail]').click()
  await exportCoursework(
    page,
    singleCard.locator('[data-coursework-home-details] [data-coursework-export-single]'),
    singleOutput,
    [singleId],
  )

  await page.locator('#home-coursework [data-open-coursework]').click()
  const manager = page.locator('#coursework-groups')
  await manager.locator(`[data-coursework="${selectedDataId}"] [data-coursework-export-select]`).check()
  await manager.locator(`[data-coursework="${selectedStarId}"] [data-coursework-export-select]`).check()
  await exportCoursework(
    page,
    page.locator('#coursework [data-export-coursework-selected]'),
    selectedOutput,
    [selectedDataId, selectedStarId],
  )

  assert.ok(unselectedId !== selectedDataId && unselectedId !== selectedStarId)
  assert.deepEqual(browserErrors, [], 'browser must not report console errors, page errors, or HTTP error responses')
} finally {
  if (context) await context.close().catch(() => {})
  if (browser) await browser.close().catch(() => {})
}
"""


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_url(url: str, process: subprocess.Popen, description: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{description} exited before becoming ready:\n{log_path.read_text(errors='replace')}")
        try:
            with urlopen(url, timeout=2) as response:
                if response.status < 400:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {description}:\n{log_path.read_text(errors='replace')}")


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def expect_calendar(path: Path, expected: dict[str, dict[str, str]]) -> None:
    calendar = Calendar.from_ical(path.read_bytes())
    events = calendar.walk("VEVENT")
    if len(events) != len(expected):
        raise RuntimeError(f"{path.name} should contain {len(expected)} events, found {len(events)}")

    actual_titles: set[str] = set()
    for event in events:
        summary = str(event.get("SUMMARY", ""))
        prefix = "作业截止："
        if not summary.startswith(prefix):
            raise RuntimeError(f"Unexpected calendar event title: {summary!r}")
        title = summary.removeprefix(prefix)
        if title not in expected:
            raise RuntimeError(f"Unexpected coursework was exported: {title}")
        if title in actual_titles:
            raise RuntimeError(f"Coursework was exported more than once: {title}")
        actual_titles.add(title)

        description = str(event.get("DESCRIPTION", ""))
        first_line = description.splitlines()[0] if description else ""
        course = expected[title]["course"]
        if first_line != f"课程：{course}":
            raise RuntimeError(f"{title} should belong to {course!r}, found {first_line!r}")

        due_at = event.decoded("DTSTART")
        if not isinstance(due_at, datetime) or due_at.utcoffset() != timedelta(0):
            raise RuntimeError(f"{title} DTSTART must be an aware UTC datetime, found {due_at!r}")
        actual_utc = due_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        if actual_utc != expected[title]["utc"]:
            raise RuntimeError(f"{title} DTSTART should be {expected[title]['utc']}, found {actual_utc}")

    if actual_titles != set(expected):
        raise RuntimeError(f"{path.name} event titles differ: {sorted(actual_titles)}")


def expected_item(title: str, course: str, offset_days: int, hour: int, minute: int) -> dict[str, str]:
    due_at = datetime.combine(date.today() + timedelta(days=offset_days), day_time(hour, minute), tzinfo=UTC)
    return {
        "title": title,
        "course": course,
        "dueAt": due_at.strftime("%Y-%m-%dT%H:%M"),
        "utc": due_at.strftime("%Y%m%dT%H%M%SZ"),
    }


def main() -> None:
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        raise RuntimeError("Install web dependencies with npm install in web-h5 before running this smoke test.")
    if not (WEB / "node_modules" / "vite").is_dir():
        raise RuntimeError("Install web dependencies with npm install in web-h5 before running this smoke test.")

    expected = {
        "single": expected_item("Calendar Single Item", "数据素养", 3, 12, 5),
        "selectedData": expected_item("Calendar Selected Data", "数据素养", 4, 14, 25),
        "selectedStar": expected_item("Calendar Selected Star", "星图设计", 5, 9, 40),
        "unselected": expected_item("Calendar Not Selected", "星图设计", 6, 17, 55),
    }
    api_port = available_port()
    web_port = available_port()
    api_url = f"http://127.0.0.1:{api_port}"
    web_url = f"http://127.0.0.1:{web_port}"
    api_process = None
    vite_process = None

    with tempfile.TemporaryDirectory(prefix="smoke-assignment-calendar-") as temporary:
        output = Path(temporary)
        environment = os.environ.copy()
        environment.update({
            "CAMPUS_DB_PATH": str(output / "campus.sqlite3"),
            "CAMPUS_CORS_ORIGINS": web_url,
            "VITE_API_BASE_URL": api_url,
        })
        api_log = output / "api.log"
        vite_log = output / "vite.log"

        try:
            with api_log.open("w", encoding="utf-8") as api_output:
                api_process = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                    cwd=ROOT,
                    env=environment,
                    stdout=api_output,
                    stderr=subprocess.STDOUT,
                )
                wait_for_url(f"{api_url}/api/health", api_process, "FastAPI", api_log)

            with vite_log.open("w", encoding="utf-8") as vite_output:
                vite_process = subprocess.Popen(
                    ["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"],
                    cwd=WEB,
                    env=environment,
                    stdout=vite_output,
                    stderr=subprocess.STDOUT,
                )
                wait_for_url(web_url, vite_process, "Vite", vite_log)

            subprocess.run(
                [
                    "node", "--input-type=module", "-e", NODE_SMOKE,
                    api_url, web_url,
                    str(output / "single.ics"), str(output / "selected.ics"),
                    json.dumps(expected, ensure_ascii=False),
                ],
                cwd=WEB,
                env=environment,
                check=True,
            )
            expect_calendar(output / "single.ics", {expected["single"]["title"]: expected["single"]})
            expect_calendar(
                output / "selected.ics",
                {
                    expected["selectedData"]["title"]: expected["selectedData"],
                    expected["selectedStar"]["title"]: expected["selectedStar"],
                },
            )
        finally:
            stop_process(vite_process)
            stop_process(api_process)

    print("Coursework single-item and selected-set ICS exports passed title, course, UTC deadline, and exclusion checks.")


if __name__ == "__main__":
    main()
