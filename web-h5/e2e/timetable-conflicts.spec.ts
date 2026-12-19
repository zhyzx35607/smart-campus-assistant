import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'

test('真实课表显示冲突双方、日期、地点和重叠时段，刷新后显示无冲突状态', async ({ page }) => {
  const databasePath = process.env.CAMPUS_DB_PATH
  if (!databasePath) throw new Error('真实课表冲突浏览器测试需要 CAMPUS_DB_PATH 指向服务端测试数据库')
  const pythonExecutable = process.env.CAMPUS_PYTHON_EXECUTABLE ?? 'python3'
  const studentId = `browser-conflicts-${randomUUID().slice(0, 8)}`
  const pageErrors: string[] = []
  const consoleErrors: string[] = []
  const serverErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('console', (message) => {
    if (message.type() !== 'error') return
    const expectedEmptyWeekExportError = message.text()
      === 'Failed to load resource: the server responded with a status of 422 (Unprocessable Entity)'
    if (expectedEmptyWeekExportError) {
      try {
        const url = new URL(message.location().url)
        if (url.pathname === '/api/course-calendar/export'
          && url.searchParams.get('student_id') === studentId
          && url.searchParams.get('week') === '3') return
      } catch {}
    }
    consoleErrors.push(message.text())
  })
  page.on('response', (response) => {
    if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`)
  })

  try {
    execFileSync(pythonExecutable, ['-c', `
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    db.execute("PRAGMA foreign_keys = ON")
    db.execute(
        "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
        (sys.argv[2], "浏览器冲突测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
    )
    for title, classroom_id, start, end in [
        ("重叠课程甲", "orbit-101", "09:00", "10:00"),
        ("重叠课程乙", "orbit-204", "09:30", "10:30"),
        ("相邻课程", "light-201", "10:30", "11:30"),
    ]:
        cursor = db.execute(
            "INSERT INTO schedule (student_id, weekday, kind, title, classroom_id, start, end) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sys.argv[2], 1, "course", title, classroom_id, start, end),
        )
        db.execute(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks) VALUES (?, ?)",
            (cursor.lastrowid, "1-2"),
        )
`, databasePath, studentId])

    const firstResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-calendar/conflicts'
        && url.searchParams.get('student_id') === studentId
    })
    const firstWeekCalendarResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-calendar/export'
        && url.searchParams.get('student_id') === studentId
        && url.searchParams.get('week') === '1'
    })
    await page.goto(`/?route=class-timetable#student_id=${studentId}`)
    expect((await firstResponse).status()).toBe(200)
    const firstWeekCalendar = await firstWeekCalendarResponse
    expect(firstWeekCalendar.status()).toBe(200)
    const weeklyCalendarIcs = await firstWeekCalendar.text()

    const pageContent = page.locator('#ct-personal-conflicts')
    await expect(pageContent.locator('.ct-conflict-item')).toHaveCount(2)
    await expect(page.locator('#ct-personal-courses')).toContainText('相邻课程')
    await expect(pageContent).not.toContainText('相邻课程')
    for (const date of ['2026-09-07', '2026-09-14']) {
      const conflict = pageContent.locator('.ct-conflict-item').filter({ hasText: date })
      await expect(conflict).toHaveCount(1)
      await expect(conflict.locator('.ct-conflict-overlap')).toContainText('09:30–10:00')
      await expect(conflict.locator('.ct-conflict-course')).toHaveCount(2)
      for (const [title, time, location] of [
        ['重叠课程甲', '09:00–10:00', '星轨教学楼 101'],
        ['重叠课程乙', '09:30–10:30', '星轨教学楼 204'],
      ]) {
        const course = conflict.locator('.ct-conflict-course').filter({ hasText: title })
        await expect(course).toContainText(time)
        await expect(course).toContainText(location)
      }
    }

    const weeklyPreview = page.locator('#ct-week-preview-events')
    await expect(page.locator('#ct-server-week')).toHaveValue('1')
    await expect(page.locator('#ct-week-preview-status')).toContainText('第 1 周')
    await expect(page.locator('#ct-week-preview-status')).toContainText('2026-09-07 至 2026-09-13')
    await expect(page.locator('#ct-week-preview-status')).toContainText('Asia/Shanghai')
    await expect(weeklyPreview).toContainText('重叠课程甲')
    await expect(weeklyPreview).toContainText('重叠课程乙')
    await expect(weeklyPreview).toContainText('相邻课程')
    await expect(weeklyPreview).toContainText('星轨教学楼 101')
    const weekDownloadButton = page.locator('#ct-week-download')
    await expect(weekDownloadButton).toBeEnabled()
    const weekDownloadPromise = page.waitForEvent('download')
    await weekDownloadButton.click()
    const weekDownload = await weekDownloadPromise
    expect(weekDownload.suggestedFilename()).toBe('course-week-1.ics')
    expect(await readFile((await weekDownload.path())!, 'utf8')).toBe(weeklyCalendarIcs)

    execFileSync(pythonExecutable, ['-c', `
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("DELETE FROM schedule WHERE student_id = ? AND title = ?", (sys.argv[2], "重叠课程乙"))
`, databasePath, studentId])
    const emptyResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-calendar/conflicts'
        && url.searchParams.get('student_id') === studentId
    })
    await page.locator('#ct-conflicts-refresh').click()
    expect((await emptyResponse).status()).toBe(200)
    await expect(pageContent).toContainText('当前学期课表无冲突。')
    await expect(pageContent.locator('.ct-conflict-item')).toHaveCount(0)
    await expect(page.locator('#ct-personal-courses')).not.toContainText('重叠课程乙')

    const weekSelector = page.locator('#ct-server-week')
    await expect(weekSelector).toBeEnabled()
    const weeklyConflictResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-calendar/conflicts'
        && url.searchParams.get('student_id') === studentId
        && url.searchParams.get('week') === '3'
    })
    const weeklyCalendarResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-calendar/export'
        && url.searchParams.get('student_id') === studentId
        && url.searchParams.get('week') === '3'
    })
    await weekSelector.selectOption('3')
    const [weeklyConflicts, weeklyCalendar] = await Promise.all([weeklyConflictResponse, weeklyCalendarResponse])
    expect(weeklyConflicts.status()).toBe(200)
    expect(await weeklyConflicts.json()).toMatchObject({
      week: 3,
      week_start: '2026-09-21',
      week_end: '2026-09-27',
      course_count: 0,
      conflict_count: 0,
      conflicts: [],
    })
    expect(weeklyCalendar.status()).toBe(422)
    await expect(page.locator('#ct-week-conflict-status')).toContainText('本周无课，且未发现课程时间冲突。')
    await expect(page.locator('#ct-week-preview-status')).toContainText('所选日期范围内没有可导出的课程。')

    await page.context().grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(page.url()).origin })
    const copyButton = page.locator('#ct-week-report-copy')
    await expect(copyButton).toBeEnabled()
    await copyButton.click()
    await expect(page.locator('#ct-week-report-status')).toContainText('中文周报已复制。')
    const copiedReport = await page.evaluate(() => navigator.clipboard.readText())
    expect(copiedReport).toContain('日期范围：2026-09-21 至 2026-09-27')
    expect(copiedReport).toContain('冲突状态：本周无课，未发现冲突')
    expect(pageErrors).toEqual([])
    expect(consoleErrors).toEqual([])
    expect(serverErrors).toEqual([])
  } finally {
    execFileSync(pythonExecutable, ['-c', `
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as db:
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("DELETE FROM schedule WHERE student_id = ?", (sys.argv[2],))
    db.execute("DELETE FROM course_calendar_terms WHERE student_id = ?", (sys.argv[2],))
`, databasePath, studentId])
  }
})
