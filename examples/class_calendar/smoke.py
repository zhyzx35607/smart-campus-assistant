#!/usr/bin/env python3
"""Exercise the H5 semester-calendar flow and independently inspect its ICS."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web-h5"
SAMPLE = ROOT / "examples" / "class_calendar" / "timetable.csv"
TERM_START = date(2026, 9, 7)
TERM_END = date(2026, 12, 18)
EXCLUDED_DATE = date(2026, 10, 12)
TIME_ZONE = "Asia/Shanghai"


def generated_vitest() -> str:
    return r'''// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'

async function waitFor(condition: () => boolean, description: string) {
  for (let attempt = 0; attempt < 200; attempt += 1) {
    if (condition()) return
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
  throw new Error(`Timed out waiting for ${description}`)
}

function setValue(selector: string, value: string) {
  const field = document.querySelector<HTMLInputElement | HTMLSelectElement>(selector)
  if (!field) throw new Error(`Missing H5 control ${selector}`)
  field.value = value
  field.dispatchEvent(new Event('input', { bubbles: true }))
  field.dispatchEvent(new Event('change', { bubbles: true }))
}

function mapColumn(selector: string, header: string) {
  const field = document.querySelector<HTMLSelectElement>(selector)
  if (!field) throw new Error(`Missing CSV mapping control ${selector}`)
  const option = Array.from(field.options).find((candidate) =>
    candidate.value.toLowerCase() === header || candidate.textContent?.trim().toLowerCase() === header,
  )
  if (!option) throw new Error(`The ${selector} mapping does not offer the ${header} CSV column`)
  field.value = option.value
  field.dispatchEvent(new Event('change', { bubbles: true }))
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.clear()
  delete (File.prototype as unknown as { text?: () => Promise<string> }).text
  vi.resetModules()
})

it('imports, maps, previews, edits, excludes, and downloads the example timetable', async () => {
  const csv = await readFile(resolve(process.cwd(), '../examples/class_calendar/timetable.csv'), 'utf8')
  Object.defineProperty(File.prototype, 'text', { value: async () => csv, configurable: true })
  const uploadedFile = new File([csv], 'timetable.csv', { type: 'text/csv' })
  const downloaded: Blob[] = []
  Object.defineProperty(URL, 'createObjectURL', {
    configurable: true,
    value: (blob: Blob) => {
      downloaded.push(blob)
      return 'blob:semester-calendar'
    },
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    expect(this.download).toMatch(/\.ics$/)
  })
  document.body.innerHTML = '<div id="app"></div>'
  await import('./main')

  const tab = document.querySelector<HTMLButtonElement>('[data-tab="class-calendar"]')
  if (!tab) throw new Error('The campus H5 navigation has no semester-calendar tab')
  tab.click()
  const fileInput = document.querySelector<HTMLInputElement>('#calendar-file')
  if (!fileInput) throw new Error('Missing timetable CSV upload control')
  Object.defineProperty(fileInput, 'files', { configurable: true, value: [uploadedFile] })
  fileInput.dispatchEvent(new Event('change', { bubbles: true }))
  await waitFor(() => Boolean(document.querySelector('#map-course option[value]')), 'CSV column mappings')

  mapColumn('#map-course', 'course')
  mapColumn('#map-weekday', 'weekday')
  mapColumn('#map-start', 'start')
  mapColumn('#map-end', 'end')
  mapColumn('#map-room', 'room')
  mapColumn('#map-weeks', 'weeks')
  setValue('#calendar-term-start', '2026-09-07')
  setValue('#calendar-term-end', '2026-12-18')
  setValue('#calendar-week-count', '15')
  setValue('#calendar-timezone', 'Asia/Shanghai')
  const setup = document.querySelector<HTMLFormElement>('#calendar-setup-form')
  if (!setup) throw new Error('Missing semester-calendar setup form')
  setup.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await waitFor(() => Boolean(document.querySelector('#calendar-preview [data-calendar-date]')), 'semester preview')

  const preview = document.querySelector<HTMLElement>('#calendar-preview')!
  const weekView = document.querySelector<HTMLButtonElement>('#calendar-view-week')
  const semesterView = document.querySelector<HTMLButtonElement>('#calendar-view-semester')
  const weekInput = document.querySelector<HTMLSelectElement>('#calendar-week')
  if (!weekView || !semesterView || !weekInput) throw new Error('Missing weekly or semester preview controls')
  expect(document.querySelector('#calendar-boundaries')?.textContent).toContain('2026-09-07 至 2026-12-18')
  semesterView.click()
  await waitFor(() => preview.querySelectorAll('[data-calendar-event][data-calendar-date]').length === 44, 'all 44 selected semester meetings')
  weekView.click()
  setValue('#calendar-week', '6')
  await waitFor(() => preview.querySelector('[data-calendar-date="2026-10-12"]') !== null, 'the selected teaching week')
  expect(preview.querySelectorAll('[data-calendar-event][data-calendar-date]')).toHaveLength(3)
  const skip = document.querySelector<HTMLButtonElement>('[data-calendar-skip="2026-10-12"]')
  if (!skip) throw new Error('The preview does not offer an exclusion control for October 12')
  skip.click()
  await waitFor(() => document.querySelector('#calendar-skipped-dates [data-calendar-date="2026-10-12"]') !== null, 'the explicit skipped-date list')
  expect(preview.querySelector('[data-calendar-date="2026-10-12"]')).toBeNull()

  semesterView.click()
  await waitFor(() => preview.querySelectorAll('[data-calendar-event][data-calendar-date]').length === 43, 'the 43 remaining semester meetings')
  const courseField = preview.querySelector<HTMLInputElement>('[data-calendar-edit="course"]')
  if (!courseField) throw new Error('The semester preview does not expose an editable course title')
  courseField.value = 'Corrected Calculus I'
  courseField.dispatchEvent(new Event('input', { bubbles: true }))
  courseField.dispatchEvent(new Event('change', { bubbles: true }))
  expect(preview.querySelector<HTMLInputElement>('[data-calendar-edit="course"]')?.value).toBe('Corrected Calculus I')
  const startField = preview.querySelector<HTMLInputElement>('[data-calendar-edit="start"]')
  if (!startField) throw new Error('The semester preview does not expose an editable start time')
  startField.value = '09:15'
  startField.dispatchEvent(new Event('input', { bubbles: true }))
  startField.dispatchEvent(new Event('change', { bubbles: true }))
  const roomField = preview.querySelector<HTMLInputElement>('[data-calendar-edit="room"]')
  if (!roomField) throw new Error('The semester preview does not expose an editable classroom')
  roomField.value = 'Science Hall 204A'
  roomField.dispatchEvent(new Event('input', { bubbles: true }))
  roomField.dispatchEvent(new Event('change', { bubbles: true }))
  expect(preview.querySelector<HTMLInputElement>('[data-calendar-edit="room"]')?.value).toBe('Science Hall 204A')

  document.querySelector<HTMLButtonElement>('#download-semester-calendar')?.click()
  expect(downloaded).toHaveLength(1)
  const calendar = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsText(downloaded[0])
  })
  await writeFile(process.env.CALENDAR_SMOKE_OUTPUT!, calendar, 'utf8')
}, 30000)
'''


def unfold_ics(source: str) -> list[str]:
    return re.sub(r"\r?\n[ \t]", "", source).splitlines()


def unescape_ics(value: str) -> str:
    return re.sub(r"\\([\\,;nN])", lambda match: "\n" if match.group(1).lower() == "n" else match.group(1), value)


def parse_ics(source: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    event: dict[str, object] | None = None
    for line in unfold_ics(source):
        if line == "BEGIN:VEVENT":
            event = {}
        elif line == "END:VEVENT":
            if event is None:
                raise AssertionError("Found END:VEVENT without an open event")
            events.append(event)
            event = None
        elif event is not None and ":" in line:
            key, value = line.split(":", 1)
            name, *parameters = key.split(";")
            if name in {"SUMMARY", "LOCATION"}:
                event[name] = unescape_ics(value)
            elif name == "DTSTART":
                tzid = next((part[5:] for part in parameters if part.startswith("TZID=")), None)
                if value.endswith("Z"):
                    start = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                else:
                    wall_time = datetime.strptime(value, "%Y%m%dT%H%M%S")
                    start = wall_time.replace(tzinfo=ZoneInfo(tzid or "UTC"))
                event[name] = start
            elif name == "DTEND":
                tzid = next((part[5:] for part in parameters if part.startswith("TZID=")), None)
                if value.endswith("Z"):
                    end = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                else:
                    wall_time = datetime.strptime(value, "%Y%m%dT%H%M%S")
                    end = wall_time.replace(tzinfo=ZoneInfo(tzid or "UTC"))
                event[name] = end
    if event is not None:
        raise AssertionError("Calendar ended with an unfinished VEVENT")
    return events


def expected_events() -> Counter[tuple[str, date]]:
    expected: Counter[tuple[str, date]] = Counter()
    courses = [
        ("Corrected Calculus I", 1, range(1, 16)),
        ("Physics Seminar", 3, range(1, 16)),
        ("Academic Writing", 5, [*range(1, 9), *range(10, 16)]),
    ]
    for course, weekday, weeks in courses:
        for week in weeks:
            meeting_date = TERM_START + timedelta(days=(week - 1) * 7 + weekday - 1)
            if TERM_START <= meeting_date <= TERM_END and meeting_date != EXCLUDED_DATE:
                expected[(course, meeting_date)] += 1
    return expected


def verify_calendar(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    events = parse_ics(source)
    assert len(events) == 43, f"Expected 43 events after exclusion, got {len(events)}"

    actual: Counter[tuple[str, date]] = Counter()
    expected_wall_times = {
        "Corrected Calculus I": time(9, 15),
        "Physics Seminar": time(13, 0),
        "Academic Writing": time(10, 30),
    }
    for event in events:
        summary = str(event.get("SUMMARY", ""))
        start = event.get("DTSTART")
        end = event.get("DTEND")
        assert summary in expected_wall_times, f"Unexpected or unedited course title {summary!r}"
        assert isinstance(start, datetime) and start.tzinfo is not None, f"{summary} has no timezone-aware DTSTART"
        assert isinstance(end, datetime) and end.tzinfo is not None, f"{summary} has no timezone-aware DTEND"
        local_start = start.astimezone(ZoneInfo(TIME_ZONE))
        local_end = end.astimezone(ZoneInfo(TIME_ZONE))
        assert local_start.time() == expected_wall_times[summary], f"Wrong selected start time for {summary}: {local_start}"
        assert local_end > local_start, f"Non-positive duration for {summary}"
        assert TERM_START <= local_start.date() <= TERM_END, f"Event outside the term: {local_start}"
        assert local_start.date() != EXCLUDED_DATE, f"Excluded class date is still exported: {local_start.date()}"
        actual[(summary, local_start.date())] += 1

    assert actual == expected_events(), f"Unexpected event dates. Missing={expected_events() - actual}, extra={actual - expected_events()}"
    assert sum(1 for event in events if event.get("LOCATION") == "Science Hall 204A") == 14, "Edited classroom was not exported for all Calculus meetings"
    assert sum(1 for event in events if event.get("LOCATION") == "Engineering 110") == 15, "Physics classroom text is missing"
    assert sum(1 for event in events if event.get("LOCATION") == "Humanities 22") == 14, "Teaching-week selection was not applied"


def main() -> None:
    if not SAMPLE.is_file():
        raise SystemExit(f"Missing self-authored timetable CSV at {SAMPLE}")
    if not (WEB / "node_modules" / "vitest").exists():
        print("Installing the H5 workspace dependencies with npm ci...")
        subprocess.run(["npm", "ci"], cwd=WEB, check=True)

    test_path = WEB / "src" / f"class_calendar_smoke_{os.getpid()}.test.ts"
    try:
        test_path.write_text(generated_vitest(), encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="class-calendar-smoke-") as temporary:
            calendar_path = Path(temporary) / "semester.ics"
            environment = os.environ.copy()
            environment["CALENDAR_SMOKE_OUTPUT"] = str(calendar_path)
            relative_test = test_path.relative_to(WEB).as_posix()
            subprocess.run(
                ["npm", "exec", "--", "vitest", "run", relative_test, "--reporter=verbose"],
                cwd=WEB,
                env=environment,
                check=True,
            )
            if not calendar_path.is_file():
                raise AssertionError("The real H5 download flow did not produce the ICS file")
            verify_calendar(calendar_path)
    finally:
        test_path.unlink(missing_ok=True)
    print("Class-calendar H5 flow passed, and its downloaded ICS independently parsed as 43 correct events.")


if __name__ == "__main__":
    main()
