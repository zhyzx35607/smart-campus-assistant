import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const sampleCsv = fileURLToPath(new URL('../../smart_campus_assistant/class_timetable/sample_timetable.csv', import.meta.url))
const courses = [
  'Introduction to Computing',
  'Calculus II',
  'Data Structures Lab',
  'Physics Seminar',
  'Academic Writing',
]

test('imports the sample timetable, reloads it, and downloads its semester calendar', async ({ page }, testInfo) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/?route=class-timetable')
  await page.locator('#ct-file').setInputFiles(sampleCsv)
  await expect(page.locator('#ct-import-status')).toContainText('已读取 5 行课程')
  await expect(page.locator('#ct-mapping-area')).toBeVisible()

  await page.locator('[name="termStart"]').fill('2026-09-07')
  await page.locator('[name="termEnd"]').fill('2026-12-27')
  await page.locator('[name="teachingWeeks"]').fill('16')
  await page.locator('[name="timeZone"]').selectOption('Asia/Shanghai')
  await page.locator('#ct-import').click()

  await expect(page.locator('#ct-import-status')).toContainText('已导入 5 门课程并保存')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  for (const course of courses) await expect(page.locator('#ct-class-list')).toContainText(course)
  await expect(page.locator('#ct-calendar')).toContainText('Introduction to Computing')
  await expect(page.locator('#ct-calendar')).toContainText('2026-09-07')

  await page.reload()
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  await expect(page.locator('#ct-class-list')).toContainText('Data Structures Lab')
  await expect(page.locator('#ct-calendar')).toContainText('Introduction to Computing')
  await expect(page.locator('#ct-boundaries')).toContainText('Asia/Shanghai')

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('class-timetable-2026-09-07-2026-12-27.ics')
  const outputPath = testInfo.outputPath(download.suggestedFilename())
  await download.saveAs(outputPath)
  const calendar = await readFile(outputPath, 'utf8')

  expect(calendar).toContain('BEGIN:VCALENDAR')
  expect(calendar).toContain('TZID:Asia/Shanghai')
  expect(calendar).toContain('SUMMARY:Introduction to Computing')
  expect(calendar.match(/^BEGIN:VEVENT$/gm)).toHaveLength(64)
  expect(calendar).not.toMatch(/^(?:ATTENDEE|ORGANIZER|EMAIL):/m)
  expect(pageErrors).toEqual([])
})
