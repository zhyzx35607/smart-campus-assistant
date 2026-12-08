import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const sampleCsv = fileURLToPath(new URL('../../smart_campus_assistant/class_timetable/sample_timetable.csv', import.meta.url))
const courses = [
  '程序设计导论',
  '微积分II',
  '数据结构实验',
  '物理研讨',
  '学术写作',
  '新生实验室说明会',
]

test('imports the sample timetable, reloads it, and downloads its semester calendar', async ({ page }, testInfo) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/?route=class-timetable')
  const templatePromise = page.waitForEvent('download')
  await page.getByRole('link', { name: '下载 CSV 模板' }).click()
  const template = await templatePromise
  const templatePath = testInfo.outputPath(template.suggestedFilename())
  await template.saveAs(templatePath)
  expect(await readFile(templatePath, 'utf8')).toContain('course,weekday,start,end,room,teacher,details_url,weeks,meeting_id')

  await page.locator('#ct-file').setInputFiles(sampleCsv)
  await expect(page.locator('#ct-import-status')).toContainText('已读取 6 行课程')
  await expect(page.locator('#ct-mapping-area')).toBeVisible()
  await expect(page.locator('[data-ct-column="weeks"]')).toHaveValue('Teaching Weeks')

  await page.locator('[name="termStart"]').fill('2026-09-07')
  await page.locator('[name="termEnd"]').fill('2026-12-18')
  await page.locator('[name="teachingWeeks"]').fill('16')
  await page.locator('[name="timeZone"]').selectOption('Asia/Shanghai')
  await page.locator('#ct-import').click()

  await expect(page.locator('#ct-import-status')).toContainText('已导入 6 门课程并保存')
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(6)
  for (const course of courses) await expect(page.locator('#ct-class-list')).toContainText(course)
  await expect(page.locator('#ct-calendar')).toContainText('程序设计导论')
  await expect(page.locator('#ct-calendar')).toContainText('2026-09-07')
  await expect(page.locator('#ct-class-list')).toContainText('教师：李老师')
  await expect(page.locator('#ct-class-list a.ct-detail-link').first()).toHaveAttribute('href', 'https://courses.nebula.example/cs101')
  await expect(page.locator('#ct-class-list')).toContainText('单周')
  await expect(page.locator('#ct-class-list')).toContainText('双周')
  const savedMeetings = await page.evaluate(() => JSON.stringify(JSON.parse(localStorage.getItem('nebula-class-timetable-v1')!).meetings))
  await expect(page.locator('#ct-overlaps')).toContainText('2026-09-21：09:00–10:30 程序设计导论 与 10:00–11:00 新生实验室说明会')
  await expect(page.locator('#ct-overlaps')).toContainText('仅预览，不会自动修改原课表')
  expect(await page.evaluate(() => JSON.stringify(JSON.parse(localStorage.getItem('nebula-class-timetable-v1')!).meetings))).toBe(savedMeetings)

  const singleExportPromise = page.waitForEvent('download')
  await page.locator('.ct-meeting').filter({ hasText: '程序设计导论' }).locator('[data-ct-export-course]').click()
  const singleExport = await singleExportPromise
  const singlePath = testInfo.outputPath(singleExport.suggestedFilename())
  await singleExport.saveAs(singlePath)
  const singleCalendar = await readFile(singlePath, 'utf8')
  expect(singleCalendar.match(/^BEGIN:VEVENT$/gm)).toHaveLength(15)
  expect(singleCalendar).toContain('SUMMARY:程序设计导论')
  expect(singleCalendar).toContain('DESCRIPTION:教师：李老师')
  expect(singleCalendar).toContain('LOCATION:北楼204')
  expect(singleCalendar).toContain('URL:https://courses.nebula.example/cs101')
  const firstUids = [...singleCalendar.matchAll(/^UID:(.+)$/gm)].map(([, uid]) => uid)
  const repeatedExportPromise = page.waitForEvent('download')
  await page.locator('.ct-meeting').filter({ hasText: '程序设计导论' }).locator('[data-ct-export-course]').click()
  const repeatedExport = await repeatedExportPromise
  const repeatedPath = testInfo.outputPath(`repeated-${repeatedExport.suggestedFilename()}`)
  await repeatedExport.saveAs(repeatedPath)
  const repeatedCalendar = await readFile(repeatedPath, 'utf8')
  expect([...repeatedCalendar.matchAll(/^UID:(.+)$/gm)].map(([, uid]) => uid)).toEqual(firstUids)

  await page.locator('#ct-week').selectOption('2')
  await expect(page.locator('#ct-calendar')).toContainText('物理研讨')
  await expect(page.locator('#ct-calendar')).not.toContainText('数据结构实验')
  await page.locator('#ct-week').selectOption('3')
  await expect(page.locator('#ct-calendar')).toContainText('数据结构实验')
  await expect(page.locator('#ct-calendar')).not.toContainText('物理研讨')
  await expect(page.locator('#ct-calendar')).toContainText('新生实验室说明会')

  await page.locator('.ct-meeting').filter({ hasText: '物理研讨' }).locator('[data-ct-edit]').click()
  await page.locator('#ct-class-form [name="room"]').fill('East Hall 110')
  await page.locator('#ct-class-form button[type="submit"]').click()
  await expect(page.locator('#ct-class-list')).toContainText('East Hall 110')

  await page.locator('#ct-exclusion-form [name="date"]').fill('2026-10-05')
  await page.locator('#ct-exclusion-form [name="reason"]').fill('国庆节')
  await page.locator('#ct-exclusion-form button[type="submit"]').click()
  await page.locator('#ct-week').selectOption('5')
  await expect(page.locator('#ct-calendar')).toContainText('国庆节')
  const excludedMonday = page.locator('.ct-week-day').filter({ hasText: '2026-10-05' })
  await expect(excludedMonday).not.toContainText('程序设计导论')
  await expect(excludedMonday).not.toContainText('Calculus II')

  await page.reload()
  await expect(page.locator('#ct-class-list .ct-meeting')).toHaveCount(6)
  await expect(page.locator('#ct-class-list')).toContainText('数据结构实验')
  await expect(page.locator('#ct-class-list')).toContainText('East Hall 110')
  await expect(page.locator('#ct-exclusions')).toContainText('2026-10-05')
  await expect(page.locator('#ct-calendar')).not.toContainText('程序设计导论')
  await expect(page.locator('#ct-calendar')).toContainText('国庆节')
  await expect(page.locator('.ct-week-day').filter({ hasText: '2026-10-05' })).not.toContainText('程序设计导论')
  await expect(page.locator('#ct-boundaries')).toContainText('Asia/Shanghai')

  await page.locator('[data-ct-view="agenda"]').click()
  await expect(page.locator('#ct-calendar .ct-agenda-day').first()).toBeVisible()
  await page.reload()
  await expect(page.locator('[data-ct-view="agenda"]')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('#ct-calendar .ct-agenda-day').first()).toBeVisible()

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('class-timetable-2026-09-07-2026-12-18.ics')
  const outputPath = testInfo.outputPath(download.suggestedFilename())
  await download.saveAs(outputPath)
  const calendar = await readFile(outputPath, 'utf8')
  const allUids = new Set([...calendar.matchAll(/^UID:(.+)$/gm)].map(([, uid]) => uid))
  const includedSingleUids = singleCalendar.split('BEGIN:VEVENT').slice(1)
    .filter((event) => !event.includes('DTSTART;TZID=Asia/Shanghai:20261005T'))
    .map((event) => /^UID:(.+)$/m.exec(event)?.[1] ?? '')

  expect(calendar).toContain('BEGIN:VCALENDAR')
  expect(calendar).toContain('TZID:Asia/Shanghai')
  expect(calendar).toContain('SUMMARY:程序设计导论')
  expect(calendar).toContain('DESCRIPTION:教师：李老师')
  expect(calendar).toContain('URL:https://courses.nebula.example/cs101')
  expect(includedSingleUids.every((uid) => allUids.has(uid))).toBe(true)
  expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:20260909T100000')
  expect(calendar).toContain('LOCATION:East Hall 110')
  expect(calendar).not.toContain('DTSTART;TZID=Asia/Shanghai:20261005T')
  expect(calendar.match(/^BEGIN:VEVENT$/gm)).toHaveLength(59)
  expect(calendar).not.toMatch(/^(?:ATTENDEE|ORGANIZER|EMAIL):/m)

  await page.locator('[name="timeZone"]').selectOption('America/New_York')
  await page.getByRole('button', { name: '保存学期设置' }).click()
  await expect(page.locator('#ct-boundaries')).toContainText('America/New_York')
  const daylightDownloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const daylightDownload = await daylightDownloadPromise
  const daylightPath = testInfo.outputPath('class-timetable-new-york.ics')
  await daylightDownload.saveAs(daylightPath)
  const daylightCalendar = await readFile(daylightPath, 'utf8')
  const daylightUids = new Set([...daylightCalendar.matchAll(/^UID:(.+)$/gm)].map(([, uid]) => uid))

  expect(daylightCalendar).toContain('TZID:America/New_York')
  expect(daylightCalendar).toContain('TZOFFSETTO:-0400')
  expect(daylightCalendar).toContain('TZOFFSETTO:-0500')
  expect(daylightCalendar).toContain('DTSTART;TZID=America/New_York:20261026T090000')
  expect(daylightCalendar).toContain('DTSTART;TZID=America/New_York:20261102T090000')
  expect(daylightUids).toEqual(allUids)
  expect(pageErrors).toEqual([])
})
