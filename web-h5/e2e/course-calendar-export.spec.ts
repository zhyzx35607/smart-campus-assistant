import { expect, test, type Page } from '@playwright/test'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'

const emptyCalendarIcs = [
  'BEGIN:VCALENDAR',
  'VERSION:2.0',
  'PRODID:-//Nebula University//Course Calendar//ZH',
  'CALSCALE:GREGORIAN',
  'END:VCALENDAR',
  '',
].join('\r\n')

type CalendarFixture = {
  studentId: string
  calendar: {
    semester: { start: string; end: string; time_zone: string }
    courses: { id: number; title: string; weekday: number; start: string; end: string; teaching_weeks: string }[]
    adjustments: []
  }
  preview: {
    start: string
    end: string
    time_zone: string
    events: { title: string; date: string; start: string; end: string; location: string }[]
    skipped: { course: string; reason: string }[]
  }
}

async function mockCalendarFixture(page: Page, fixture: CalendarFixture) {
  await page.route('**/api/course-calendar**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const body = request.method() === 'POST' ? request.postDataJSON() as { student_id?: string } | null : null

    if (url.pathname === '/api/course-calendar'
      && request.method() === 'GET'
      && url.searchParams.get('student_id') === fixture.studentId) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fixture.calendar) })
      return
    }
    if (url.pathname === '/api/course-calendar/preview'
      && request.method() === 'POST'
      && body?.student_id === fixture.studentId) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fixture.preview) })
      return
    }
    if (url.pathname === '/api/course-calendar/export'
      && request.method() === 'POST'
      && body?.student_id === fixture.studentId) {
      await route.fulfill({ status: 200, contentType: 'text/calendar; charset=utf-8', body: emptyCalendarIcs })
      return
    }
    await route.continue()
  })
}

async function exportAndAssertEmptyCalendar(page: Page, studentId: string, outputEnv: string) {
  const outputPath = process.env[outputEnv]
  if (!outputPath) throw new Error(`缺少冒烟输出路径：${outputEnv}。`)

  const exportResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/export'
      && response.request().method() === 'POST'
  })
  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const [exportResponse, download] = await Promise.all([exportResponsePromise, downloadPromise])

  expect(exportResponse.ok()).toBeTruthy()
  expect(exportResponse.headers()['content-type']).toMatch(/^text\/calendar(?:;|$)/i)
  expect(exportResponse.request().postDataJSON()).toEqual({
    student_id: studentId,
    reminder_minutes: 0,
    export_start: '2026-09-07',
    export_end: '2026-09-25',
  })

  const resolvedOutputPath = resolve(outputPath)
  await mkdir(dirname(resolvedOutputPath), { recursive: true })
  await download.saveAs(resolvedOutputPath)
  const downloadedCalendar = await readFile(resolvedOutputPath, 'utf8')
  expect(downloadedCalendar).toContain('BEGIN:VCALENDAR')
  expect(downloadedCalendar).toContain('END:VCALENDAR')
  expect(downloadedCalendar.match(/BEGIN:VEVENT/g) ?? []).toHaveLength(0)
  expect(download.suggestedFilename()).toMatch(/\.ics$/)
}

test('学生可从真实个人课表导出学期日历', async ({ page }) => {
  const outputPath = process.env.COURSE_CALENDAR_SMOKE_OUTPUT
  const schedulePath = process.env.COURSE_CALENDAR_SMOKE_SCHEDULE
  const screenshotPath = process.env.COURSE_CALENDAR_SMOKE_SCREENSHOT
  const exportStart = '2026-09-07'
  const exportEnd = '2026-12-25'
  if (!outputPath || !schedulePath) throw new Error('缺少冒烟输出路径。')

  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  const scheduleResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar'
      && url.searchParams.get('student_id') === 'demo-001'
      && response.request().method() === 'GET'
  })
  await page.goto('/?route=class-timetable')
  const scheduleResponse = await scheduleResponsePromise
  expect(scheduleResponse.ok()).toBeTruthy()
  const schedule = await scheduleResponse.json() as Record<string, unknown>
  await mkdir(dirname(schedulePath), { recursive: true })
  await writeFile(schedulePath, JSON.stringify(schedule, null, 2), 'utf8')

  const reminder = page.locator('#ct-reminder')
  await expect(reminder).toBeVisible()
  await expect(reminder.locator('option')).toHaveCount(3)
  await expect(reminder.locator('option').nth(0)).toHaveAttribute('value', '0')
  await expect(reminder.locator('option').nth(1)).toHaveAttribute('value', '10')
  await expect(reminder.locator('option').nth(2)).toHaveAttribute('value', '30')
  await reminder.selectOption('30')

  await page.locator('#ct-export-start').fill(exportStart)
  await page.locator('#ct-export-end').fill(exportEnd)
  const previewResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/preview'
      && response.request().method() === 'POST'
  })
  await page.locator('#ct-preview').click()
  const previewResponse = await previewResponsePromise
  expect(previewResponse.ok()).toBeTruthy()
  expect(previewResponse.request().postDataJSON()).toEqual({
    student_id: 'demo-001',
    export_start: exportStart,
    export_end: exportEnd,
  })
  const previewData = await previewResponse.json() as {
    start: string
    end: string
    events: { title: string; date: string }[]
    skipped: { course: string; reason: string }[]
  }
  expect(previewData.start).toBe(exportStart)
  expect(previewData.end).toBe(exportEnd)
  const eventCounts = previewData.events.reduce<Record<string, number>>((counts, event) => {
    counts[event.title] = (counts[event.title] ?? 0) + 1
    return counts
  }, {})
  expect(eventCounts).toEqual({ 数据素养: 15, 星图设计: 8, 协作写作: 8, 数字叙事: 8 })
  expect(previewData.skipped).toEqual([])

  const preview = page.locator('.ct-calendar-preview')
  await expect(preview).toBeVisible()
  await expect(preview.locator('.ct-preview-zone')).toContainText(`${exportStart} 至 ${exportEnd}`)
  await expect(preview.locator('.ct-preview-events li')).toHaveCount(39)
  await expect(preview.locator('.ct-preview-events')).toContainText('数据素养')
  await expect(preview.locator('.ct-preview-events')).toContainText('星图设计')
  await expect(preview.locator('.ct-preview-events')).toContainText('协作写作')
  await expect(preview.locator('.ct-preview-events')).toContainText('数字叙事')
  await expect(preview.locator('h4').nth(1)).toHaveText('跳过课程（0）')
  await expect(preview.locator('.ct-muted')).toHaveText('没有跳过课程。')
  if (screenshotPath) {
    const resolvedScreenshotPath = resolve(screenshotPath)
    await mkdir(dirname(resolvedScreenshotPath), { recursive: true })
    await preview.screenshot({ path: resolvedScreenshotPath })
  }

  const exportButton = page.locator('#ct-export')
  await expect(exportButton).toBeEnabled()
  const exportResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/export'
      && response.request().method() === 'POST'
  })
  const downloadPromise = page.waitForEvent('download')
  await exportButton.click()
  const [exportResponse, download] = await Promise.all([exportResponsePromise, downloadPromise])
  expect(exportResponse.ok()).toBeTruthy()
  expect(exportResponse.headers()['content-type']).toMatch(/^text\/calendar(?:;|$)/i)
  expect(exportResponse.request().postDataJSON()).toEqual({
    student_id: 'demo-001',
    reminder_minutes: 30,
    export_start: exportStart,
    export_end: exportEnd,
  })

  const responseCalendar = await exportResponse.text()
  await download.saveAs(resolve(outputPath))
  const downloadedCalendar = await readFile(outputPath, 'utf8')
  expect(downloadedCalendar).toBe(responseCalendar)
  expect(download.suggestedFilename()).toMatch(/\.ics$/)
  expect(pageErrors).toEqual([])
})

test('缺少课程时间时预览会显示跳过原因并导出空日历', async ({ page }) => {
  const fixture: CalendarFixture = {
    studentId: 'missing-time',
    calendar: {
      semester: { start: '2026-09-07', end: '2026-09-25', time_zone: 'Asia/Shanghai' },
      courses: [{
        id: 102,
        title: '时间未定课程',
        weekday: 1,
        start: '',
        end: '10:00',
        teaching_weeks: '1-3',
      }],
      adjustments: [],
    },
    preview: {
      start: '2026-09-07',
      end: '2026-09-25',
      time_zone: 'Asia/Shanghai',
      events: [],
      skipped: [{ course: '时间未定课程', reason: '缺少课程开始或结束时间，无法确定课程时间。' }],
    },
  }
  await mockCalendarFixture(page, fixture)

  const calendarResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar'
      && url.searchParams.get('student_id') === fixture.studentId
      && response.request().method() === 'GET'
  })
  await page.goto(`/?route=class-timetable#student_id=${fixture.studentId}`)
  const calendarResponse = await calendarResponsePromise
  expect(calendarResponse.ok()).toBeTruthy()

  await page.locator('#ct-export-start').fill('2026-09-07')
  await page.locator('#ct-export-end').fill('2026-09-25')
  const previewResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/preview'
      && response.request().method() === 'POST'
  })
  await page.locator('#ct-preview').click()
  const previewResponse = await previewResponsePromise
  expect(previewResponse.ok()).toBeTruthy()
  expect(previewResponse.request().postDataJSON()).toEqual({
    student_id: fixture.studentId,
    export_start: '2026-09-07',
    export_end: '2026-09-25',
  })

  const preview = page.locator('.ct-calendar-preview')
  await expect(preview).toBeVisible()
  await expect(preview.locator('.ct-preview-events li')).toHaveCount(0)
  await expect(preview.locator('h4').nth(0)).toHaveText('可导出课程（0）')
  await expect(preview.locator('.ct-preview-skipped li')).toHaveCount(1)
  await expect(preview.locator('.ct-preview-skipped li').first()).toContainText('时间未定课程')
  await expect(preview.locator('.ct-preview-skipped li').first()).toContainText('缺少课程开始或结束时间，无法确定课程时间。')

  await expect(page.locator('#ct-export')).toBeEnabled()
  await exportAndAssertEmptyCalendar(page, fixture.studentId, 'COURSE_CALENDAR_SMOKE_MISSING_TIME_OUTPUT')
})

test('空课表预览和导出均没有课程事件', async ({ page }) => {
  const fixture: CalendarFixture = {
    studentId: 'empty-calendar',
    calendar: {
      semester: { start: '2026-09-07', end: '2026-09-25', time_zone: 'Asia/Shanghai' },
      courses: [],
      adjustments: [],
    },
    preview: {
      start: '2026-09-07',
      end: '2026-09-25',
      time_zone: 'Asia/Shanghai',
      events: [],
      skipped: [],
    },
  }
  await mockCalendarFixture(page, fixture)

  const calendarResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar'
      && url.searchParams.get('student_id') === fixture.studentId
      && response.request().method() === 'GET'
  })
  await page.goto(`/?route=class-timetable#student_id=${fixture.studentId}`)
  const calendarResponse = await calendarResponsePromise
  expect(calendarResponse.ok()).toBeTruthy()

  await page.locator('#ct-export-start').fill('2026-09-07')
  await page.locator('#ct-export-end').fill('2026-09-25')
  const previewResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/preview'
      && response.request().method() === 'POST'
  })
  await page.locator('#ct-preview').click()
  const previewResponse = await previewResponsePromise
  expect(previewResponse.ok()).toBeTruthy()
  expect(previewResponse.request().postDataJSON()).toEqual({
    student_id: fixture.studentId,
    export_start: '2026-09-07',
    export_end: '2026-09-25',
  })

  const preview = page.locator('.ct-calendar-preview')
  await expect(preview).toBeVisible()
  await expect(preview.locator('.ct-preview-events li')).toHaveCount(0)
  await expect(preview.locator('h4').nth(0)).toHaveText('可导出课程（0）')
  await expect(preview.locator('.ct-preview-skipped li')).toHaveCount(0)
  await expect(preview.locator('h4').nth(1)).toHaveText('跳过课程（0）')
  await expect(preview.locator('.ct-muted').first()).toHaveText('所选日期范围内没有可导出的课程。')
  await expect(preview.locator('.ct-muted').nth(1)).toHaveText('没有跳过课程。')

  await expect(page.locator('#ct-export')).toBeEnabled()
  await exportAndAssertEmptyCalendar(page, fixture.studentId, 'COURSE_CALENDAR_SMOKE_EMPTY_CALENDAR_OUTPUT')
})
