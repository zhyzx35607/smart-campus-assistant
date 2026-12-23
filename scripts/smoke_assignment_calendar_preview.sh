#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/web-h5"
TMP_ROOT="${TMPDIR:-/tmp}"
OUTPUT_DIR="${ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT:-$(mktemp -d "$TMP_ROOT/assignment-calendar-preview-output.XXXXXX")}"
WORK_DIR="$(mktemp -d "$TMP_ROOT/assignment-calendar-preview-work.XXXXXX")"

mkdir -p "$OUTPUT_DIR"
: > "$OUTPUT_DIR/commands.log"
rm -f "$OUTPUT_DIR/campus.sqlite3"
export ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT="$OUTPUT_DIR"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$WEB/.playwright-cache}"
unset VITE_API_BASE_URL

cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

echo "事项日历预览冒烟产物：$OUTPUT_DIR"
run_logged() {
  local command_label="$1"
  local log_file="$2"
  shift 2
  printf 'COMMAND=%s\n' "$command_label" | tee -a "$OUTPUT_DIR/commands.log"
  set +e
  "$@" 2>&1 | tee "$log_file"
  local command_status=${PIPESTATUS[0]}
  set -e
  printf 'EXIT_CODE=%s\n' "$command_status" | tee -a "$OUTPUT_DIR/commands.log"
  return "$command_status"
}

check_prepared_environment() {
  set -e
  test -d "$WEB/node_modules/@playwright/test"
  test -x "$WEB/node_modules/.bin/vite"
  test -s "$WEB/dist/index.html"
  "$PYTHON" -c 'import fastapi, uvicorn'
  (
    cd "$WEB"
    node --input-type=module -e 'import { access } from "node:fs/promises"; import { chromium } from "@playwright/test"; await access(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || chromium.executablePath())'
  )
}

if [[ "${ASSIGNMENT_CALENDAR_PREVIEW_REUSE_PREPARED:-0}" == "1" ]]; then
  PYTHON="${SMOKE_PYTHON:-python3}"
  echo "复用 CI 已安装依赖与正式构建，执行完整性预检……"
  run_logged "preflight installed dependencies, Chromium, and web-h5/dist/index.html" "$OUTPUT_DIR/prepared-check.log" check_prepared_environment
else
  echo "干净安装 Web H5 依赖……"
  run_logged "npm --prefix web-h5 ci" "$OUTPUT_DIR/npm-install.log" npm --prefix "$WEB" ci
  echo "执行 Web H5 正式构建……"
  run_logged "npm --prefix web-h5 run build" "$OUTPUT_DIR/npm-build.log" npm --prefix "$WEB" run build

  PYTHON="$WORK_DIR/venv/bin/python"
  run_logged "python3 -m venv <temporary-venv>" "$OUTPUT_DIR/python-venv.log" python3 -m venv "$WORK_DIR/venv"
  run_logged "<temporary-venv>/python -m pip install -r server/requirements.txt" "$OUTPUT_DIR/python-install.log" "$PYTHON" -m pip install --disable-pip-version-check -r "$ROOT/server/requirements.txt"
fi
export SMOKE_PYTHON="$PYTHON"

cd "$WEB"
set +e
node --input-type=module <<'NODE' 2>&1 | tee "$ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT/run.log"
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createServer } from 'node:net'
import { access, appendFile, mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve, basename } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from '@playwright/test'

const root = resolve(process.cwd(), '..')
const outputDirectory = process.env.ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT
const browserTimezone = 'Pacific/Kiritimati'
const timedTitle = 'SMOKE: 跨 UTC 日期截止'
const allDayTitle = 'SMOKE: 全天阅读'
const missingTitle = 'SMOKE: 缺少截止日期'
const courseName = '计算思维'
const databasePath = resolve(outputDirectory, 'campus.sqlite3')
const previewSelectors = [
  '#assignment-calendar-review',
  '[data-assignment-calendar-preview]',
  '[data-calendar-deadline-preview]',
  '[data-deadline-preview]',
  '[data-assignment-preview]',
  '#assignment-calendar-preview',
  '[role="region"][aria-label*="日历预览"]',
]
let api
let vite
let browser
let context
let page
let apiLog = ''
let viteLog = ''
const httpErrors = []
const commandLog = resolve(outputDirectory, 'commands.log')

async function freePort() {
  const listener = createServer()
  await new Promise((resolveListen, reject) => {
    listener.once('error', reject)
    listener.listen(0, '127.0.0.1', resolveListen)
  })
  const { port } = listener.address()
  await new Promise((resolveClose, reject) => listener.close(error => error ? reject(error) : resolveClose()))
  return port
}

function start(command, args, cwd, environment, onOutput) {
  const child = spawn(command, args, { cwd, env: environment, stdio: ['ignore', 'pipe', 'pipe'] })
  child.stdout.on('data', chunk => onOutput(chunk.toString()))
  child.stderr.on('data', chunk => onOutput(chunk.toString()))
  child.on('error', error => onOutput(`\nProcess error: ${error.message}\n`))
  return child
}

async function waitForUrl(url, child, description, timeout = 90_000) {
  const expires = Date.now() + timeout
  while (Date.now() < expires) {
    if (child.exitCode !== null) throw new Error(`${description} exited early (code ${child.exitCode}).`)
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(2_000) })
      if (response.status >= 500) httpErrors.push(`${response.status} ${url}`)
      if (response.ok) return
    } catch {}
    await delay(250)
  }
  throw new Error(`Timed out waiting for ${description}.`)
}

async function stop(child) {
  if (!child || child.exitCode !== null) return
  const exited = new Promise(resolveExit => child.once('exit', resolveExit))
  child.kill('SIGTERM')
  await Promise.race([exited, delay(5_000)])
  if (child.exitCode === null) child.kill('SIGKILL')
}

function locatePreview() {
  return page.locator(previewSelectors.join(', '))
}

async function visiblePreview() {
  let preview = locatePreview().first()
  if (await preview.count() && await preview.isVisible()) return preview

  const trigger = page.locator('#export-assignment-calendar')
  assert.ok(await trigger.count(), '页面应提供进入事项日历核对/预览的操作。')
  await trigger.click()
  preview = locatePreview().first()
  await preview.waitFor({ state: 'visible', timeout: 15_000 })
  return preview
}

function unfoldCalendar(content) {
  assert.match(content, /\r\n/, 'download must use CRLF iCalendar line endings')
  assert.match(content, /BEGIN:VCALENDAR\r\n/, 'download must be a VCALENDAR')
  return content.replace(/\r\n[ \t]/g, '')
}

function eventsFromCalendar(content) {
  return [...unfoldCalendar(content).matchAll(/BEGIN:VEVENT\r\n(.*?)END:VEVENT/gs)]
    .map(match => match[1].split('\r\n').filter(Boolean))
}

function property(lines, name) {
  return lines.find(line => line.startsWith(`${name}:`) || line.startsWith(`${name};`)) ?? ''
}

async function textWithinPreview(preview) {
  return (await preview.innerText()).replace(/\s+/g, ' ').trim()
}

async function assertCount(preview, expected) {
  const countLocator = preview.locator('[data-selected-count], [data-calendar-event-count], [data-preview-count]')
  if (await countLocator.count()) {
    assert.match(await countLocator.first().innerText(), new RegExp(`\\b${expected}\\b`), `preview should show ${expected} selected events`)
    return
  }
  const text = await textWithinPreview(preview)
  assert.match(
    text,
    new RegExp(`(?:共|已选择|选择|选中|事件数|事项数)?\\s*${expected}\\s*(?:项|个|条|件|个事件|项事项|events?)`, 'i'),
    `preview should show ${expected} selected events`,
  )
}

async function assertRowStatus(preview, title, statusPattern, description) {
  const rowSelectors = '[data-preview-item], [data-calendar-preview-item], [data-assignment-preview-item], [data-deadline-item], li, tr, article'
  const rows = await preview.locator(rowSelectors).allInnerTexts()
  const matchingRow = rows.map(text => text.replace(/\s+/g, ' ').trim()).find(text => text.includes(title))
  if (matchingRow) {
    assert.match(matchingRow, statusPattern, `${description} status should be visible in its preview row`)
    return
  }
  const text = await textWithinPreview(preview)
  const titleIndex = text.indexOf(title)
  assert.notEqual(titleIndex, -1, `preview should include ${title}`)
  const neighborhood = text.slice(Math.max(0, titleIndex - 80), titleIndex + title.length + 180)
  assert.match(neighborhood, statusPattern, `${description} status should be visible near its title`)
}

async function assertTimezone(preview) {
  const browserZone = await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)
  assert.equal(browserZone, browserTimezone, 'browser context should use the intended UTC+14 timezone')
  const text = await textWithinPreview(preview)
  assert.match(text, /Pacific\/Kiritimati|UTC\s*\+\s*14(?::00)?|GMT\s*\+\s*14(?::00)?/i, 'preview should identify the active timezone')
  assert.match(text, /00:30|12:30\s*AM/i, 'timed deadline should be shown in the selected local timezone')
  return browserZone
}

function maskSensitive(page, preview) {
  return [
    page.locator('#student'),
    page.locator('#student-id'),
  ]
}

async function findCalendarAction(preview) {
  const download = preview.locator('#assignment-calendar-download')
  if (await download.count()) return download
  const inPreview = preview.getByRole('button', { name: /下载.*(?:日历|ICS)|生成.*(?:日历|ICS)/i }).first()
  if (await inPreview.count()) return inPreview
  return page.locator('#export-assignment-calendar')
}

async function assertBlockedDownload(action, preview) {
  if (await action.isDisabled()) {
    const text = `${await textWithinPreview(preview)} ${await page.locator('#assignment-status').innerText().catch(() => '')}`
    assert.match(text, /缺少.{0,8}(?:截止)?日期|无.{0,6}(?:截止)?日期|未设置.{0,6}(?:截止)?日期|补充.{0,6}日期/i, 'missing-date selection should explain why download is blocked')
    return 'disabled'
  }

  const downloadResult = page.waitForEvent('download', { timeout: 1_500 })
    .then(download => ({ download }), () => null)
  await action.click()
  assert.equal(await downloadResult, null, 'selected item without a deadline must not download a calendar')
  const text = `${await textWithinPreview(preview).catch(() => '')} ${await page.locator('#assignment-status').innerText().catch(() => '')} ${await page.locator('#assignments').innerText()}`
  assert.match(text, /缺少.{0,8}(?:截止)?日期|无.{0,6}(?:截止)?日期|未设置.{0,6}(?:截止)?日期|补充.{0,6}日期/i, 'missing-date selection should explain why download is blocked')
  return 'rejected'
}

async function downloadCalendar(action, artifactName) {
  const downloadPromise = page.waitForEvent('download', { timeout: 15_000 })
  await action.click()
  const download = await downloadPromise
  assert.equal(download.suggestedFilename(), 'coursework-deadlines.ics')
  const fileName = `${artifactName}-${basename(download.suggestedFilename())}`
  const calendarPath = resolve(outputDirectory, fileName)
  await download.saveAs(calendarPath)
  return { download, calendarPath }
}

async function assertNoDownloadOnClick(action, description) {
  const downloadResult = page.waitForEvent('download', { timeout: 1_000 })
    .then(download => ({ download }), () => null)
  await action.click()
  assert.equal(await downloadResult, null, `${description} must not download a calendar`)
}

async function savePreviewScreenshot(preview, fileName) {
  const screenshotPath = resolve(outputDirectory, fileName)
  await preview.screenshot({ path: screenshotPath, animations: 'disabled' })
  return screenshotPath
}

try {
  await mkdir(outputDirectory, { recursive: true })
  await access(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || chromium.executablePath())
  const apiPort = await freePort()
  const webPort = await freePort()
  const apiUrl = `http://127.0.0.1:${apiPort}`
  const webUrl = `http://127.0.0.1:${webPort}`
  await access(resolve(process.cwd(), 'dist/index.html'))
  await appendFile(commandLog, `COMMAND=${process.env.SMOKE_PYTHON} -m uvicorn server.main:app --host 127.0.0.1 --port ${apiPort}\n`)
  const apiEnvironment = {
    ...process.env,
    CAMPUS_DB_PATH: databasePath,
    CAMPUS_CORS_ORIGINS: webUrl,
  }
  api = start(
    process.env.SMOKE_PYTHON,
    ['-m', 'uvicorn', 'server.main:app', '--host', '127.0.0.1', '--port', String(apiPort)],
    root,
    apiEnvironment,
    chunk => { apiLog += chunk },
  )
  await waitForUrl(`${apiUrl}/api/health`, api, 'Campus API')
  await appendFile(commandLog, 'API_READY_EXIT_CODE=0\n')

  await appendFile(commandLog, `COMMAND=${process.execPath} node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port ${webPort} --strictPort\n`)
  vite = start(
    process.execPath,
    ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'],
    process.cwd(),
    process.env,
    chunk => { viteLog += chunk },
  )
  await waitForUrl(webUrl, vite, 'Vite application')
  await appendFile(commandLog, 'PRODUCTION_PREVIEW_READY_EXIT_CODE=0\n')

  browser = await chromium.launch({
    headless: true,
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined,
  })
  const browserVersion = browser.version()
  context = await browser.newContext({ acceptDownloads: true, timezoneId: browserTimezone })
  page = await context.newPage()
  page.setDefaultTimeout(15_000)
  page.setDefaultNavigationTimeout(30_000)
  const pageErrors = []
  const consoleErrors = []
  page.on('pageerror', error => pageErrors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  page.on('response', response => {
    if (response.status() >= 500) httpErrors.push(`${response.status()} ${response.url()}`)
  })

  await page.goto(`${webUrl}/#student_id=demo-001&api_base=${encodeURIComponent(apiUrl)}`)
  await page.locator('nav [data-tab="assignments"]').click()
  await page.locator('#assignments').waitFor({ state: 'visible' })

  const csv = [
    'title,deadline,estimated_minutes,course,due_at,notes',
    `${timedTitle},2030-06-02,75,${courseName},2030-06-02T00:30,Timed deadline crosses the UTC date boundary`,
    `${allDayTitle},2030-06-03,30,${courseName},,Legacy date-only deadline`,
    `${missingTitle},,20,${courseName},,No deadline supplied`,
  ].join('\n')
  await page.locator('#assignment-import [name="assignments"]').setInputFiles({
    name: 'assignment-calendar-preview-smoke.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(csv, 'utf8'),
  })
  await page.locator('#assignment-import button').click()

  const timedCard = page.locator('#assignment-list [data-assignment]').filter({ hasText: timedTitle })
  const allDayCard = page.locator('#assignment-list [data-assignment]').filter({ hasText: allDayTitle })
  const missingCard = page.locator('#assignment-list [data-assignment]').filter({ hasText: missingTitle })
  await timedCard.waitFor({ state: 'visible' })
  await allDayCard.waitFor({ state: 'visible' })
  await missingCard.waitFor({ state: 'visible' })
  assert.equal(await page.locator('#assignment-list [data-assignment]').count(), 3, 'all fixture assignments should be imported')
  assert.equal(await page.locator('[data-export-assignment]:checked').count(), 3, 'all three imported assignments should initially be selected')
  assert.equal(await timedCard.getAttribute('data-assignment').then(Boolean), true, 'timed assignment should have a stable export identifier')
  assert.equal(await allDayCard.getAttribute('data-assignment').then(Boolean), true, 'all-day assignment should have a stable export identifier')

  const timedId = await timedCard.getAttribute('data-assignment')
  const allDayId = await allDayCard.getAttribute('data-assignment')
  const preview = await visiblePreview()
  let previewText = await textWithinPreview(preview)
  for (const title of [timedTitle, allDayTitle, missingTitle]) {
    assert.ok(previewText.includes(title), `preview should show ${title}`)
  }
  assert.ok(previewText.includes(courseName), 'preview should show the course')
  assert.ok(previewText.includes('2030-06-02'), 'preview should show the timed deadline date in browser-local time')
  assert.ok(previewText.includes('2030-06-03'), 'preview should show the all-day deadline date')
  await assertCount(preview, 3)
  const timezone = await assertTimezone(preview)
  await assertRowStatus(preview, timedTitle, /本地时间|定时|具体时间|指定时间|timed/i, 'timed deadline')
  await assertRowStatus(preview, allDayTitle, /全天|纯日期|日期事项|all.day|date.only/i, 'date-only deadline')
  await assertRowStatus(preview, missingTitle, /无法导出|未填写.{0,8}(?:截止)?日期|缺少.{0,8}(?:截止)?日期|无.{0,6}(?:截止)?日期|未设置.{0,6}(?:截止)?日期|补充.{0,6}日期|missing.{0,8}date/i, 'missing deadline')

  const previewScreenshot = await savePreviewScreenshot(preview, 'assignment-calendar-preview.redacted.png')

  const exportAction = await findCalendarAction(preview)
  const blockedMode = await assertBlockedDownload(exportAction, preview)
  await assertNoDownloadOnClick(page.locator('#assignment-calendar-cancel'), 'canceling the review')
  assert.match(await page.locator('#assignment-status').innerText(), /已取消导出/, 'canceling should report that no export was made')

  const allDayCheckbox = allDayCard.locator('[data-export-assignment]')
  const missingCheckbox = missingCard.locator('[data-export-assignment]')
  await missingCheckbox.uncheck()
  await allDayCheckbox.uncheck()
  assert.equal(await page.locator('[data-export-assignment]:checked').count(), 1, 'deselecting two items should leave one selected deadline')
  await allDayCheckbox.check()
  assert.equal(await page.locator('[data-export-assignment]:checked').count(), 2, 'reselecting one item should leave two selected deadlines')
  await page.locator('#export-assignment-calendar').click()
  await preview.waitFor({ state: 'visible' })
  await assertCount(preview, 2)
  previewText = await textWithinPreview(preview)
  assert.ok(previewText.includes(courseName), 'adjusted batch preview should retain the course')
  assert.ok(previewText.includes('2030-06-02'), 'adjusted batch preview should retain the timed local date')
  assert.ok(previewText.includes('2030-06-03'), 'adjusted batch preview should retain the all-day date')
  await assertTimezone(preview)
  const validExportAction = await findCalendarAction(preview)
  const { calendarPath } = await downloadCalendar(validExportAction, 'batch')
  const downloadStatus = page.locator('#assignment-calendar-download-status')
  await downloadStatus.waitFor({ state: 'visible' })
  assert.match(await downloadStatus.innerText(), /已下载\s*2\s*个截止事项/, 'successful download should be shown in the review')
  assert.equal(await page.locator('#assignment-calendar-import-help').isVisible(), true, 'download result should show calendar import guidance')
  const downloadScreenshot = await savePreviewScreenshot(preview, 'assignment-calendar-download.redacted.png')

  const downloaded = await readFile(calendarPath, 'utf8')
  const events = eventsFromCalendar(downloaded)
  assert.equal(events.length, 2, 'ICS should contain exactly the two selected valid deadline events')
  const timedEvent = events.find(lines => property(lines, 'SUMMARY').includes(timedTitle))
  const allDayEvent = events.find(lines => property(lines, 'SUMMARY').includes(allDayTitle))
  assert.ok(timedEvent, 'ICS should include the timed deadline')
  assert.ok(allDayEvent, 'ICS should include the date-only deadline')
  assert.ok(!events.some(lines => property(lines, 'SUMMARY').includes(missingTitle)), 'ICS must exclude the missing-date assignment')
  assert.equal(property(timedEvent, 'UID'), `UID:${encodeURIComponent(timedId)}@nebula-campus`, 'timed event UID should preserve its assignment ID')
  assert.equal(property(allDayEvent, 'UID'), `UID:${encodeURIComponent(allDayId)}@nebula-campus`, 'date-only event UID should preserve its assignment ID')
  assert.ok(property(timedEvent, 'DESCRIPTION').includes(`课程：${courseName}`), 'timed event should include its course')
  assert.ok(property(allDayEvent, 'DESCRIPTION').includes(`课程：${courseName}`), 'all-day event should include its course')
  assert.equal(property(timedEvent, 'DTSTART'), 'DTSTART:20300601T103000Z', '2030-06-02 00:30 in UTC+14 should export as June 1 10:30 UTC')
  assert.equal(property(allDayEvent, 'DTSTART'), 'DTSTART;VALUE=DATE:20300603')
  assert.equal(property(allDayEvent, 'DTEND'), 'DTEND;VALUE=DATE:20300604')

  await page.locator('#assignment-calendar-return').click()
  await timedCard.locator('[data-assignment-calendar]').click()
  await preview.waitFor({ state: 'visible' })
  await assertCount(preview, 1)
  previewText = await textWithinPreview(preview)
  assert.ok(previewText.includes(timedTitle), 'the assignment-card export entry should open that assignment')
  assert.ok(previewText.includes(courseName), 'the assignment-card preview should show the course')
  assert.ok(previewText.includes('2030-06-02'), 'the assignment-card preview should show the local deadline date')
  await assertTimezone(preview)
  const singleItemAction = await findCalendarAction(preview)
  const { calendarPath: singleItemCalendarPath } = await downloadCalendar(singleItemAction, 'detail')
  const singleItemEvents = eventsFromCalendar(await readFile(singleItemCalendarPath, 'utf8'))
  assert.equal(singleItemEvents.length, 1, 'the assignment-card entry should download exactly one event')
  assert.ok(property(singleItemEvents[0], 'SUMMARY').includes(timedTitle), 'single-item ICS should include the selected assignment')
  assert.ok(property(singleItemEvents[0], 'DESCRIPTION').includes(`课程：${courseName}`), 'single-item ICS should include its course')
  assert.equal(property(singleItemEvents[0], 'DTSTART'), 'DTSTART:20300601T103000Z', 'single-item ICS should preserve UTC conversion')

  await page.locator('#assignment-calendar-return').click()
  await missingCard.locator('[data-assignment-calendar]').click()
  await preview.waitFor({ state: 'visible' })
  await assertCount(preview, 1)
  const missingItemAction = await findCalendarAction(preview)
  assert.equal(await missingItemAction.isDisabled(), true, 'the assignment-card entry must also block a missing-date item')
  assert.match(await textWithinPreview(preview), /缺少截止日期|未填写截止日期/, 'single-item preview should explain the missing deadline')

  assert.deepEqual(httpErrors, [], 'API and frontend should not return HTTP 5xx responses')
  assert.deepEqual(pageErrors, [], 'browser should not emit uncaught page errors')
  assert.deepEqual(consoleErrors, [], 'browser should not emit console errors')

  await writeFile(resolve(outputDirectory, 'result.json'), JSON.stringify({
    timezone,
    browser: `Chromium ${browserVersion}`,
    servedBuildArtifact: 'web-h5/dist/index.html via vite preview',
    fixtureCount: 3,
    selectedExportCount: events.length,
    missingDeadlineDownloadBlocked: blockedMode,
    batchExportEntry: 'passed',
    assignmentCardExportEntry: 'passed',
    cancellation: 'passed',
    timedStartUtc: property(timedEvent, 'DTSTART'),
    allDayStart: property(allDayEvent, 'DTSTART'),
    downloads: [
      { entry: 'assignment-list batch export', events: events.length, file: basename(calendarPath) },
      { entry: 'assignment-card detail export', events: singleItemEvents.length, file: basename(singleItemCalendarPath) },
    ],
    screenshots: [previewScreenshot, downloadScreenshot],
  }, null, 2), 'utf8')
  console.log(`真实 Chromium ${browserVersion} 验证通过：导入、列表批量入口、单项入口、选择调整、取消/缺日期阻断、时区核对、下载和 ICS 解析。`)
} catch (error) {
  if (page && !page.isClosed()) {
    try {
      const preview = locatePreview().first()
      if (await preview.isVisible()) {
        await preview.screenshot({ path: resolve(outputDirectory, 'assignment-calendar-preview.failure.redacted.png'), animations: 'disabled' })
      } else {
        await page.screenshot({
          path: resolve(outputDirectory, 'assignment-calendar-preview.failure.redacted.png'),
          fullPage: true,
          animations: 'disabled',
          mask: maskSensitive(page, preview),
        })
      }
    } catch {}
  }
  throw error
} finally {
  await context?.close().catch(() => {})
  await browser?.close().catch(() => {})
  await stop(vite)
  await stop(api)
  await writeFile(resolve(outputDirectory, 'api.log'), apiLog, 'utf8')
  await writeFile(resolve(outputDirectory, 'vite.log'), viteLog, 'utf8')
}
NODE
smoke_status=${PIPESTATUS[0]}
set -e
printf 'COMMAND=bash scripts/smoke_assignment_calendar_preview.sh\nEXIT_CODE=%s\n' "$smoke_status" | tee -a "$ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT/commands.log"
exit "$smoke_status"
