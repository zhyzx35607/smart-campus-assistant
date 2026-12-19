import { expect, test } from '@playwright/test'
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'

test('学生可从真实个人课表导出学期日历', async ({ page }) => {
  const outputPath = process.env.COURSE_CALENDAR_SMOKE_OUTPUT
  const schedulePath = process.env.COURSE_CALENDAR_SMOKE_SCHEDULE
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

  const exportButton = page.locator('#ct-export')
  await expect(exportButton).toBeEnabled()
  const exportResponsePromise = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/course-calendar/export'
      && response.request().method() === 'POST'
  })
  await exportButton.click()
  const exportResponse = await exportResponsePromise
  expect(exportResponse.ok()).toBeTruthy()
  expect(exportResponse.headers()['content-type']).toMatch(/^text\/calendar(?:;|$)/i)
  expect(exportResponse.request().postDataJSON()).toEqual({
    student_id: 'demo-001',
    reminder_minutes: 30,
  })

  const responseCalendar = await exportResponse.text()
  const exportStatus = page.locator('#ct-personal-export-status')
  await expect(exportStatus).toContainText('已准备')
  await expect(exportStatus).toContainText('日期范围')
  await expect(exportStatus).toContainText('时区')
  const downloadButton = page.locator('#ct-export-download')
  await expect(downloadButton).toBeEnabled()
  const downloadPromise = page.waitForEvent('download')
  await downloadButton.click()
  const download = await downloadPromise
  await download.saveAs(resolve(outputPath))
  const downloadedCalendar = await (await import('node:fs/promises')).readFile(outputPath, 'utf8')
  expect(downloadedCalendar).toBe(responseCalendar)
  expect(download.suggestedFilename()).toMatch(/\.ics$/)

  await reminder.selectOption('10')
  await expect(downloadButton).toBeDisabled()
  expect(pageErrors).toEqual([])
})
