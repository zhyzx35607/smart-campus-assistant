#!/usr/bin/env python3
"""真实浏览器验收首次使用课程作业示例及日历导出流程。"""

from __future__ import annotations

import os
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


NODE_SMOKE = r"""
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from '@playwright/test'

const [apiUrl, webUrl, databasePath, artifactDirectory] = process.argv.slice(1)
const root = process.env.SMOKE_ROOT
const webDirectory = process.env.SMOKE_WEB
const apiPort = new URL(apiUrl).port
const apiEnvironment = {
  ...process.env,
  CAMPUS_DB_PATH: databasePath,
  CAMPUS_CORS_ORIGINS: new URL(webUrl).origin,
}
let api
let vite
let browser
let context
let page
const pageErrors = []
const consoleErrors = []
const serverErrors = []

function forwardOutput(name, child) {
  for (const stream of [child.stdout, child.stderr]) {
    stream.on('data', chunk => {
      process.stdout.write(`[${name}] ${chunk.toString()}`)
    })
  }
  child.on('error', error => process.stdout.write(`[${name}] process error: ${error.message}\n`))
}

function startApi() {
  api = spawn(process.env.SMOKE_PYTHON || 'python3', [
    '-m', 'uvicorn', 'server.main:app', '--host', '127.0.0.1', '--port', apiPort,
  ], { cwd: root, env: apiEnvironment, stdio: ['ignore', 'pipe', 'pipe'] })
  forwardOutput('api', api)
}

function startVite() {
  vite = spawn(process.execPath, [
    'node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', new URL(webUrl).port, '--strictPort',
  ], {
    cwd: webDirectory,
    env: { ...process.env, VITE_API_BASE_URL: apiUrl },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  forwardOutput('vite', vite)
}

async function waitForUrl(url, child, description, timeout = 90_000) {
  const startedAt = Date.now()
  while (Date.now() - startedAt < timeout) {
    if (child.exitCode !== null) {
      throw new Error(`${description} exited early with code ${child.exitCode}.`)
    }
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(2_000) })
      if (response.ok) return
    } catch {}
    await delay(250)
  }
  throw new Error(`Timed out waiting for ${description} at ${url}.`)
}

async function stop(child) {
  if (!child || child.exitCode !== null) return
  const exited = new Promise(resolveExit => child.once('exit', resolveExit))
  child.kill('SIGTERM')
  await Promise.race([exited, delay(5_000)])
  if (child.exitCode === null) child.kill('SIGKILL')
}

async function stopServices() {
  await stop(vite)
  await stop(api)
}

async function startServices() {
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, 'FastAPI', 120_000)
  startVite()
  await waitForUrl(webUrl, vite, 'Vite')
}

function clearDemoStudentCourseSchedule() {
  const fixture = spawnSync(process.env.SMOKE_PYTHON || 'python3', [
    '-c', [
      'import sqlite3, sys',
      'connection = sqlite3.connect(sys.argv[1])',
      'connection.execute("PRAGMA foreign_keys = ON")',
      'cursor = connection.execute("DELETE FROM schedule WHERE student_id = ? AND kind = ?", ("demo-001", "course"))',
      'connection.commit()',
      'print(cursor.rowcount)',
      'connection.close()',
    ].join('; '),
    databasePath,
  ], { encoding: 'utf8' })
  assert.equal(fixture.status, 0, `could not prepare a no-course schedule fixture: ${fixture.stderr}`)
  process.stdout.write(`Removed ${fixture.stdout.trim()} seeded course meeting(s) from demo-001's temporary schedule.\n`)
}

async function scheduledCourses() {
  const response = await fetch(`${apiUrl}/api/tools/query_course_schedule`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ student_id: 'demo-001', kind: 'course' }),
  })
  assert.equal(response.status, 200, `course schedule should return HTTP 200, received ${response.status}`)
  const payload = await response.json()
  assert.ok(Array.isArray(payload.items), 'course schedule tool should return an items array')
  return payload.items
}

async function openFreshPage() {
  context = await browser.newContext({ timezoneId: 'Asia/Shanghai', acceptDownloads: true })
  page = await context.newPage()
  page.setDefaultTimeout(30_000)
  page.setDefaultNavigationTimeout(30_000)
  page.on('pageerror', error => pageErrors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  page.on('response', response => {
    if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`)
  })
  page.on('dialog', dialog => void dialog.accept())
  await page.goto(webUrl)
  await page.locator('#home-coursework-list').waitFor({ state: 'visible' })
}

async function closePageContext() {
  if (!context) return
  await context.close()
  context = undefined
  page = undefined
}

async function courseworkFromApi() {
  const response = await fetch(`${apiUrl}/api/coursework?student_id=demo-001&time_zone=Asia%2FShanghai`)
  assert.equal(response.status, 200, `coursework list should return HTTP 200, received ${response.status}`)
  const payload = await response.json()
  assert.ok(Array.isArray(payload.items), 'coursework API should return an items array')
  return payload.items
}

async function takeScreenshot(name) {
  const filePath = `${artifactDirectory}/${name}.png`
  await page.screenshot({ path: filePath, fullPage: true })
  process.stdout.write(`Screenshot: ${filePath}\n`)
}

function findButtonByText(expression) {
  return page.getByRole('button', { name: expression }).first()
}

function parseCalendar(content) {
  assert.match(content, /\r\n/, 'calendar should use CRLF iCalendar line endings')
  const unfolded = content.replace(/\r\n[ \t]/g, '')
  assert.match(unfolded, /BEGIN:VCALENDAR\r\n/, 'download should contain a VCALENDAR')
  const events = [...unfolded.matchAll(/BEGIN:VEVENT\r\n(.*?)END:VEVENT/gs)].map(match =>
    match[1].split('\r\n').filter(Boolean),
  )
  return events.map(lines => {
    const summary = lines.find(line => line.startsWith('SUMMARY:'))?.slice('SUMMARY:'.length) ?? ''
    const start = lines.find(line => line.startsWith('DTSTART:'))?.slice('DTSTART:'.length) ?? ''
    const title = summary.replace(/^作业截止：/, '').replace(/\\([\\,;])/g, '$1').replace(/\\n/g, '\n')
    assert.ok(title, 'calendar event should include a summary')
    assert.match(start, /^\d{8}T\d{6}Z$/, `calendar event ${title} should have a UTC DTSTART`)
    return { title, start }
  })
}

function toCalendarUtc(value) {
  return new Date(value).toISOString().replace(/[-:]/g, '').replace('.000Z', 'Z')
}

async function assertSampleDeadlines(samples) {
  assert.equal(samples.length, 3, 'first use should create three sample coursework items')
  const localTimes = samples.map(item => {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(new Date(item.due_at))
    const values = Object.fromEntries(parts.map(part => [part.type, part.value]))
    assert.equal(values.hour, '23', `${item.title} should be due at 23:59 Asia/Shanghai time`)
    assert.equal(values.minute, '59', `${item.title} should be due at 23:59 Asia/Shanghai time`)
    return `${values.year}-${values.month}-${values.day}`
  })
  const dayNumbers = [...new Set(localTimes)].map(date => Date.parse(`${date}T00:00:00Z`) / 86_400_000).sort((a, b) => a - b)
  const todayParts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date())
  const todayValues = Object.fromEntries(todayParts.map(part => [part.type, part.value]))
  const todayNumber = Date.parse(`${todayValues.year}-${todayValues.month}-${todayValues.day}T00:00:00Z`) / 86_400_000
  const offsets = dayNumbers.map(day => day - todayNumber)
  assert.deepEqual(offsets, [2, 4, 7], 'sample deadlines should be on +2, +4 and +7 Asia/Shanghai calendar days')
}

try {
  await startServices()
  clearDemoStudentCourseSchedule()
  assert.deepEqual(await scheduledCourses(), [], 'demo-001 should have no scheduled courses for the no-course first-use flow')
  process.stdout.write('Verified demo-001 has no scheduled courses in the temporary SQLite database.\n')
  const browserOptions = { headless: true }
  if (process.env.SMOKE_CHROMIUM_EXECUTABLE) browserOptions.executablePath = process.env.SMOKE_CHROMIUM_EXECUTABLE
  browser = await chromium.launch(browserOptions)
  await openFreshPage()

  const coldState = await courseworkFromApi()
  assert.deepEqual(coldState, [], 'fresh SQLite should start without coursework')
  await page.locator('[data-tab="coursework"]').click()
  await page.locator('#coursework-groups').waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').count(), 0, 'cold start should show no coursework cards')
  await takeScreenshot('01-cold-start-empty')
  process.stdout.write('Stage 1/6 passed: cold-start browser context and SQLite database contain no coursework.\n')

  const loadButton = findButtonByText(/示例/)
  assert.ok(await loadButton.count(), 'coursework manager should provide a load-samples button')
  const loadResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/coursework/demo-samples',
  )
  await loadButton.click()
  const loadResponse = await loadResponsePromise
  assert.ok(loadResponse.ok(), `loading samples should succeed, received HTTP ${loadResponse.status()}`)
  const samples = await courseworkFromApi()
  await assertSampleDeadlines(samples)
  await page.locator('#coursework-app [data-coursework]').first().waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').count(), 3, 'UI should show all three sample items')
  assert.equal(await page.locator('#coursework-app [data-coursework] .coursework-sample-badge').count(), 3, 'all sample coursework cards should show the visible sample label')
  for (const item of samples) {
    const card = page.locator(`#coursework-app [data-coursework-title="${item.title}"]`)
    const displayedDeadline = (await card.locator('.coursework-deadline').textContent())?.trim()
    const expectedDeadline = await page.evaluate(dueAt => new Intl.DateTimeFormat('zh-CN', {
      year: 'numeric', month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit',
    }).format(new Date(dueAt)), item.due_at)
    assert.equal(displayedDeadline, expectedDeadline, `${item.title} should display its saved deadline in the browser timezone`)
  }
  await takeScreenshot('02-samples-loaded')
  process.stdout.write('Stage 2/6 passed: the UI loaded three visibly labelled sample deadlines at +2, +4 and +7 days, displayed each saved deadline, and set all deadlines to 23:59 Asia/Shanghai time.\n')

  const courseField = page.locator('#coursework-form [name="course"]')
  assert.equal(await courseField.evaluate(field => field.tagName), 'INPUT', 'a student without scheduled courses should be able to enter a personal course name')
  const course = '新生自定义课程'
  const title = 'SMOKE First Use Real Coursework'
  const dueAt = await page.evaluate(() => {
    const due = new Date()
    due.setDate(due.getDate() + 10)
    due.setHours(20, 15, 0, 0)
    const pad = number => String(number).padStart(2, '0')
    return `${due.getFullYear()}-${pad(due.getMonth() + 1)}-${pad(due.getDate())}T${pad(due.getHours())}:${pad(due.getMinutes())}`
  })
  await courseField.fill(course)
  await page.locator('#coursework-form [name="title"]').fill(title)
  await page.locator('#coursework-form [name="due_at"]').fill(dueAt)
  await page.locator('#coursework-form [name="notes"]').fill('真实新增作业，移除示例后仍应保留。')
  const createResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/coursework',
  )
  await page.locator('#coursework-form button[type="submit"]').click()
  const createResponse = await createResponsePromise
  assert.equal(createResponse.status(), 201, `real coursework should be created with HTTP 201, received ${createResponse.status()}`)
  const afterCreate = await courseworkFromApi()
  assert.equal(afterCreate.length, 4, 'three samples and one real item should be persisted before export')
  const realItem = afterCreate.find(item => item.title === title)
  assert.ok(realItem, 'API should contain the newly created real coursework item')
  assert.equal(realItem.course, course, 'real coursework should use the entered free-text personal course name')
  await page.locator(`#coursework-app [data-coursework-title="${title}"]`).waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').count(), 4, 'UI should show three samples and one real item')
  await takeScreenshot('03-real-coursework-added')
  process.stdout.write('Stage 3/6 passed: real coursework was saved through the UI with a free-text personal course name despite an empty schedule.\n')

  const exportButton = page.locator('#coursework-app [data-export-coursework]')
  const exportResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'GET' && new URL(response.url()).pathname === '/api/coursework/export',
  )
  const downloadPromise = page.waitForEvent('download')
  await exportButton.click()
  const [exportResponse, download] = await Promise.all([exportResponsePromise, downloadPromise])
  assert.ok(exportResponse.ok(), `calendar export API should succeed, received HTTP ${exportResponse.status()}`)
  assert.equal(download.suggestedFilename(), 'coursework-deadlines.ics', 'UI should download the coursework ICS file')
  const calendarPath = `${artifactDirectory}/coursework-deadlines.ics`
  await download.saveAs(calendarPath)
  const calendar = parseCalendar(await readFile(calendarPath, 'utf8'))
  assert.equal(calendar.length, 4, 'calendar download should contain all three samples and the real item')
  const eventsByTitle = new Map(calendar.map(event => [event.title, event.start]))
  for (const item of afterCreate) {
    assert.equal(eventsByTitle.get(item.title), toCalendarUtc(item.due_at), `ICS DTSTART for “${item.title}” should match its saved deadline`)
  }
  process.stdout.write(`Calendar artifact: ${calendarPath}\n`)
  process.stdout.write('Stage 4/6 passed: downloaded ICS contains all four items with DTSTART matching each API deadline in UTC.\n')

  const removeButton = findButtonByText(/移除.*示例|删除.*示例|清除.*示例/)
  assert.ok(await removeButton.count(), 'coursework manager should provide a remove-samples button')
  const removeResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'DELETE' && new URL(response.url()).pathname === '/api/coursework/demo-samples',
  )
  await removeButton.click()
  const removeResponse = await removeResponsePromise
  assert.ok(removeResponse.ok(), `removing samples should succeed, received HTTP ${removeResponse.status()}`)
  const afterRemoval = await courseworkFromApi()
  assert.deepEqual(afterRemoval.map(item => item.title), [title], 'removing samples should preserve only the real coursework item')
  assert.equal(await page.locator('#coursework-app [data-coursework]').count(), 1, 'UI should show only the real coursework item after removal')
  await takeScreenshot('04-samples-removed')
  process.stdout.write('Stage 5/6 passed: all sample items were removed while the real item remained.\n')

  await closePageContext()
  await stopServices()
  await startServices()
  await openFreshPage()
  await page.locator('[data-tab="coursework"]').click()
  await page.locator('#coursework-groups').waitFor({ state: 'visible' })
  const afterRestart = await courseworkFromApi()
  assert.deepEqual(afterRestart.map(item => item.title), [title], 'restarted API should retain the real coursework and no sample items')
  await page.locator(`#coursework-app [data-coursework-title="${title}"]`).waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').count(), 1, 'fresh browser context after restart should show the persisted real item')
  await takeScreenshot('05-restart-real-coursework-retained')
  assert.deepEqual(pageErrors, [], 'student page should not report uncaught browser errors')
  process.stdout.write(`Browser diagnostics: ${pageErrors.length} uncaught page errors, ${consoleErrors.length} console.error messages, ${serverErrors.length} HTTP responses with status 500 or higher.\n`)
  assert.deepEqual(consoleErrors, [], 'student page should not report console.error messages')
  assert.deepEqual(serverErrors, [], 'API and web servers should not return HTTP responses with status 500 or higher')
  process.stdout.write('Stage 6/6 passed: after API and Vite restart, a fresh browser context still shows the real item and no examples.\n')
  process.stdout.write('First-use coursework end-to-end smoke passed.\n')
} catch (error) {
  process.stderr.write(`${error?.stack ?? error}\n`)
  process.stderr.write(`Browser diagnostics: ${pageErrors.length} uncaught page errors, ${consoleErrors.length} console.error messages, ${serverErrors.length} HTTP responses with status 500 or higher.\n`)
  for (const message of consoleErrors) process.stderr.write(`console.error: ${message}\n`)
  for (const response of serverErrors) process.stderr.write(`HTTP error response: ${response}\n`)
  process.exitCode = 1
} finally {
  if (context) await context.close().catch(() => {})
  if (browser) await browser.close().catch(() => {})
  await stopServices()
}
"""


def main() -> int:
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        print("web-h5/@playwright/test is not installed. Install the project dependencies before running this smoke.", file=sys.stderr)
        return 2
    if not shutil.which("python3"):
        print("python3 was not found.", file=sys.stderr)
        return 2
    if not shutil.which("node"):
        print("node was not found.", file=sys.stderr)
        return 2

    temp_root = os.environ.get("TMPDIR")
    artifact_directory = Path(tempfile.mkdtemp(prefix="coursework-first-use-smoke-", dir=temp_root))
    log_path = artifact_directory / "smoke.log"
    database_path = artifact_directory / "campus.sqlite3"
    api_port = free_port()
    web_port = free_port()
    environment = os.environ.copy()
    browser_store = Path(environment.get("PLAYWRIGHT_BROWSERS_PATH", "/root/.cache/ms-playwright"))
    command_environment = {
        **environment,
        "SMOKE_ROOT": str(ROOT),
        "SMOKE_WEB": str(WEB),
        "SMOKE_PYTHON": sys.executable,
        "TMPDIR": "/tmp",
        "PLAYWRIGHT_BROWSERS_PATH": str(browser_store),
    }
    command = [
        "node", "--input-type=module", "-e", NODE_SMOKE,
        f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}/",
        str(database_path), str(artifact_directory),
    ]
    print(f"Smoke artifacts: {artifact_directory}")
    print(f"Combined stdout/stderr log: {log_path}")
    print("Playwright browser installation is disabled. Reusing the configured browser cache.")
    if command_environment.get("SMOKE_CHROMIUM_EXECUTABLE"):
        print(f"Using cached Chromium executable: {command_environment['SMOKE_CHROMIUM_EXECUTABLE']}")

    with log_path.open("wb") as log_file:
        try:
            process = subprocess.Popen(
                command, cwd=WEB, env=command_environment, start_new_session=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
            )
            try:
                assert process.stdout is not None
                selector = selectors.DefaultSelector()
                selector.register(process.stdout, selectors.EVENT_READ)
                deadline = time.monotonic() + 360
                timed_out = False

                def forward_output(timeout: float) -> bool:
                    for key, _ in selector.select(timeout):
                        chunk = os.read(key.fd, 65_536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        log_file.write(chunk)
                        log_file.flush()
                        sys.stdout.buffer.write(chunk)
                        sys.stdout.buffer.flush()
                    return bool(selector.get_map())

                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        timed_out = True
                        break
                    forward_output(min(remaining, 0.25))
                if timed_out:
                    print("Smoke timed out after 360 seconds. Stopping services started by this run.", file=sys.stderr)
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    shutdown_deadline = time.monotonic() + 5
                    while selector.get_map() and time.monotonic() < shutdown_deadline:
                        forward_output(0.1)
                    if process.poll() is None:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    process.wait()
                    while selector.get_map():
                        forward_output(0.1)
                    return_code = 1
                else:
                    return_code = process.wait()
                selector.close()
            except BaseException:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                raise
        except OSError as error:
            print(f"Could not start the smoke runner: {error}", file=sys.stderr)
            return_code = 1

    if return_code:
        print(f"First-use coursework smoke failed with exit code {return_code}.", file=sys.stderr)
        print(f"Full log: {log_path}", file=sys.stderr)
        return return_code

    print("First-use coursework smoke passed.")
    print(f"Full log: {log_path}")
    print("Screenshots:")
    for image_name in (
        "01-cold-start-empty.png",
        "02-samples-loaded.png",
        "03-real-coursework-added.png",
        "04-samples-removed.png",
        "05-restart-real-coursework-retained.png",
    ):
        print(f"  {artifact_directory / image_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
