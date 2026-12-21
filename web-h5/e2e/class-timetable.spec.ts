import { expect, test } from '@playwright/test'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname } from 'node:path'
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
  const consoleErrors: string[] = []
  const serverErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  page.on('response', (response) => {
    if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`)
  })

  await page.goto('/?route=class-timetable')
  const templatePromise = page.waitForEvent('download')
  await page.getByRole('link', { name: '下载 CSV 模板' }).click()
  const template = await templatePromise
  const templatePath = testInfo.outputPath(template.suggestedFilename())
  await template.saveAs(templatePath)
  expect(await readFile(templatePath, 'utf8')).toContain('course,weekday,start,end,room,weeks')

  const sampleContent = await readFile(sampleCsv, 'utf8')
  const missingWeeksCsv = testInfo.outputPath('sample-missing-weeks.csv')
  await mkdir(dirname(missingWeeksCsv), { recursive: true })
  await writeFile(missingWeeksCsv, sampleContent.replaceAll(',Weekly', ','))
  await page.locator('#ct-file').setInputFiles(missingWeeksCsv)
  await expect(page.locator('#ct-import-status')).toContainText('已读取 5 行课程')
  await expect(page.locator('#ct-mapping-area')).toBeVisible()
  await expect(page.locator('[data-ct-column="weeks"]')).toHaveValue('Teaching Weeks')

  await page.locator('[name="termStart"]').fill('2026-09-07')
  await page.locator('[name="termEnd"]').fill('2026-12-18')
  await page.locator('[name="teachingWeeks"]').fill('16')
  await page.locator('[name="timeZone"]').selectOption('Asia/Shanghai')
  await expect(page.locator('#ct-options')).toContainText('第 1 教学周周一（学期开始）')
  await expect(page.locator('#ct-options')).toContainText('必须选择周一，系统不会自动调整日期')

  await page.locator('[name="termStart"]').fill('2026-09-08')
  await page.locator('#ct-options button[type="submit"]').click()
  await expect(page.locator('#ct-import-status')).toContainText('学期开始日期必须是第 1 教学周的周一')
  await expect(page.locator('[name="termStart"]')).toHaveValue('2026-09-08')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('学期开始日期必须是第 1 教学周的周一')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(0)
  await page.locator('[name="termStart"]').fill('2026-09-07')
  await page.locator('#ct-options button[type="submit"]').click()
  await expect(page.locator('#ct-import-status')).toContainText('学期设置已保存')

  const missingWeeks = page.locator('#ct-missing-weeks')
  await expect(missingWeeks).toBeVisible()
  await expect(missingWeeks).toHaveValue('')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('请明确选择')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(0)

  await missingWeeks.selectOption('odd')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('已导入 5 门课程并保存')
  await expect(page.locator('#ct-class-list .ct-meeting').filter({ hasText: '单周' })).toHaveCount(4)

  await missingWeeks.selectOption('even')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('已导入 5 门课程并保存')
  await expect(page.locator('#ct-class-list .ct-meeting').filter({ hasText: '双周' })).toHaveCount(4)

  await missingWeeks.selectOption('specified')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('请明确选择')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  await page.locator('#ct-missing-weeks-value').fill('1-3')
  await page.locator('#ct-import').click()
  await expect(page.locator('#ct-import-status')).toContainText('已导入 5 门课程并保存')
  await expect(page.locator('#ct-class-list')).toContainText('第 1, 2, 3 周')

  await missingWeeks.selectOption('weekly')
  await page.locator('#ct-import').click()

  await expect(page.locator('#ct-import-status')).toContainText('已导入 5 门课程并保存')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  for (const course of courses) await expect(page.locator('#ct-class-list')).toContainText(course)
  await expect(page.locator('#ct-calendar')).toContainText('Introduction to Computing')
  await expect(page.locator('#ct-calendar')).toContainText('2026-09-07')
  await expect(page.locator('#ct-class-list')).toContainText('单周')
  await expect(page.locator('#ct-class-list')).toContainText('双周')

  await page.locator('#ct-week').selectOption('2')
  await expect(page.locator('#ct-calendar')).toContainText('Physics Seminar')
  await expect(page.locator('#ct-calendar')).not.toContainText('Data Structures Lab')
  await page.locator('#ct-week').selectOption('3')
  await expect(page.locator('#ct-calendar')).toContainText('Data Structures Lab')
  await expect(page.locator('#ct-calendar')).not.toContainText('Physics Seminar')

  await page.locator('#ct-class-form [name="course"]').fill('Temporary overlap')
  await page.locator('#ct-class-form [name="weekday"]').selectOption('1')
  await page.locator('#ct-class-form [name="start"]').fill('09:30')
  await page.locator('#ct-class-form [name="end"]').fill('10:00')
  await page.locator('#ct-class-form [name="room"]').fill('Test room')
  await page.locator('#ct-class-form button[type="submit"]').click()
  expect(await page.locator('#ct-class-form [name="weeks"]').evaluate((input) => (input as HTMLInputElement).validity.valid)).toBe(false)
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  await page.locator('#ct-class-form [name="weeks"]').fill('每周')
  await page.locator('#ct-class-form button[type="submit"]').click()
  await expect(page.locator('#ct-class-list')).toContainText('Temporary overlap')
  await expect(page.locator('#ct-overlaps')).toContainText('发现')
  await page.locator('.ct-meeting').filter({ hasText: 'Temporary overlap' }).locator('[data-ct-delete]').click()
  await expect(page.locator('#ct-overlaps')).toContainText('当前课程没有时间重叠')

  await page.locator('[data-ct-edit]').filter({ has: page.getByText('修改') }).nth(3).click()
  await page.locator('#ct-class-form [name="room"]').fill('East Hall 110')
  await page.locator('#ct-class-form button[type="submit"]').click()
  await expect(page.locator('#ct-class-list')).toContainText('East Hall 110')

  await page.locator('#ct-exclusion-form [name="date"]').fill('2026-10-05')
  await page.locator('#ct-exclusion-form [name="reason"]').fill('国庆节')
  await page.locator('#ct-exclusion-form button[type="submit"]').click()
  await page.locator('#ct-week').selectOption('5')
  await expect(page.locator('#ct-calendar')).toContainText('国庆节')
  const excludedMonday = page.locator('.ct-week-day').filter({ hasText: '2026-10-05' })
  await expect(excludedMonday).not.toContainText('Introduction to Computing')
  await expect(excludedMonday).not.toContainText('Calculus II')

  await page.reload()
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(5)
  await expect(page.locator('#ct-class-list')).toContainText('Data Structures Lab')
  await expect(page.locator('#ct-class-list')).toContainText('East Hall 110')
  await expect(page.locator('#ct-exclusions')).toContainText('2026-10-05')
  await expect(page.locator('#ct-calendar')).not.toContainText('Introduction to Computing')
  await expect(page.locator('#ct-calendar')).toContainText('国庆节')
  await expect(page.locator('.ct-week-day').filter({ hasText: '2026-10-05' })).not.toContainText('Introduction to Computing')
  await expect(page.locator('#ct-boundaries')).toContainText('Asia/Shanghai')

  await page.locator('[data-ct-view="agenda"]').click()
  await expect(page.locator('#ct-calendar .ct-agenda-day').first()).toBeVisible()
  await page.reload()
  await expect(page.locator('[data-ct-view="agenda"]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('#ct-calendar .ct-agenda-day').first()).toBeVisible()
  await expect(page.locator('#ct-local-export-summary')).toContainText('5 门课程')
  await expect(page.locator('#ct-local-export-summary')).toContainText('58 个实际课程事件')
  await expect(page.locator('#ct-local-export-summary')).toContainText('实际日期范围：2026-09-07 至 2026-12-17')

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-local-export').click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('class-timetable-2026-09-07-2026-12-18.ics')
  const outputPath = process.env.COURSE_CALENDAR_SMOKE_LOCAL_OUTPUT
    ?? testInfo.outputPath(download.suggestedFilename())
  await mkdir(dirname(outputPath), { recursive: true })
  await download.saveAs(outputPath)
  const calendar = await readFile(outputPath, 'utf8')

  expect(calendar).toContain('BEGIN:VCALENDAR')
  expect(calendar).toContain('TZID:Asia/Shanghai')
  expect(calendar).toContain('SUMMARY:Introduction to Computing')
  expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:20260909T100000')
  expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:20261001T150000')
  expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:20261218T093000')
  expect(calendar).toContain('LOCATION:East Hall 110')
  expect(calendar).not.toContain('DTSTART;TZID=Asia/Shanghai:20261005T')
  expect(calendar.match(/^BEGIN:VEVENT$/gm)).toHaveLength(58)
  expect(calendar).not.toMatch(/^(?:ATTENDEE|ORGANIZER|EMAIL):/m)
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(serverErrors).toEqual([])
})
