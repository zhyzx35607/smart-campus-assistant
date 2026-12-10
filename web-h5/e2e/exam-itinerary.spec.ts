import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

function localDateAfter(days: number): string {
  const value = new Date()
  value.setDate(value.getDate() + days)
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

async function addExam(
  page: Page,
  fields: { title: string; date: string; start: string; duration: string; location: string; packing: string; course?: string },
) {
  const form = page.locator('#exam-itinerary-form')
  const previousCount = await page.locator('[data-exam]').count()
  if (fields.course) await form.locator('[name="course"]').selectOption({ label: fields.course })
  await form.locator('[name="title"]').fill(fields.title)
  await form.locator('[name="date"]').fill(fields.date)
  await form.locator('[name="start"]').fill(fields.start)
  await form.locator('[name="duration_minutes"]').fill(fields.duration)
  await form.locator('[name="location"]').fill(fields.location)
  await form.locator('[name="packing_items"]').fill(fields.packing)
  await form.getByRole('button', { name: '添加考试' }).click()
  await expect(page.locator('[data-exam]')).toHaveCount(previousCount + 1)
}

function examCard(page: Page, title: string) {
  return page.locator('[data-exam]').filter({ has: page.locator('h4').getByText(title, { exact: true }) })
}

test('可将个人课表中的本地课程关联到考试', async ({ page }) => {
  await page.goto('/?route=class-timetable')
  const courseForm = page.locator('#ct-class-form')
  await courseForm.locator('[name="course"]').fill('星图数据可视化')
  await courseForm.locator('[name="weekday"]').selectOption('2')
  await courseForm.locator('[name="start"]').fill('14:00')
  await courseForm.locator('[name="end"]').fill('15:30')
  await courseForm.locator('[name="room"]').fill('知行楼 305')
  await courseForm.getByRole('button', { name: '添加课程' }).click()
  await expect(page.locator('#ct-class-list')).toContainText('星图数据可视化')

  await page.locator('nav [data-tab="exam-itinerary"]').click()
  await expect(page.locator('#exam-itinerary')).toBeVisible()
  const courseSelect = page.locator('#exam-course')
  await expect(courseSelect.locator('option', { hasText: '星图数据可视化' })).toHaveCount(1)

  await addExam(page, {
    course: '星图数据可视化', title: '星图数据可视化期末考核', date: localDateAfter(8),
    start: '14:00', duration: '90', location: '知行楼 305', packing: '校园卡',
  })
  await expect(examCard(page, '星图数据可视化期末考核')).toContainText('星图数据可视化')
  await examCard(page, '星图数据可视化期末考核').locator('[data-exam-delete]').click()
  await expect(page.locator('[data-exam]')).toHaveCount(0)
})

test('学生登记、调整并打印个人考试行程', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/')
  const itineraryTab = page.locator('nav [data-tab="exam-itinerary"]')
  await itineraryTab.click()
  await expect(page.locator('#exam-itinerary')).toBeVisible()
  await expect(page.locator('#exam-course')).toContainText('数据素养')

  const examDate = localDateAfter(8)
  await addExam(page, {
    course: '数据素养', title: '数据素养综合应用考核', date: examDate,
    start: '09:00', duration: '120', location: '明理楼 204 教室',
    packing: '校园卡\n黑色签字笔',
  })
  await expect(page.locator('[data-exam]')).toHaveCount(1)

  await addExam(page, {
    title: '媒介史闭卷考', date: examDate,
    start: '10:30', duration: '90', location: '文澜楼 301 教室', packing: '学生证',
  })
  await addExam(page, {
    title: '统计方法测验', date: localDateAfter(10),
    start: '23:30', duration: '90', location: '明理楼 110 教室', packing: '计算器',
  })

  await expect(page.locator('[data-exam]')).toHaveCount(3)
  await expect(page.locator('[data-exam-conflict]')).toHaveCount(2)
  const first = examCard(page, '数据素养综合应用考核')
  const second = examCard(page, '媒介史闭卷考')
  await expect(first).toContainText('媒介史闭卷考')
  await expect(first).toContainText('文澜楼 301 教室')
  await expect(second).toContainText('数据素养综合应用考核')
  await expect(examCard(page, '统计方法测验')).toContainText('23:30–01:00（次日）')

  await second.locator('[data-exam-edit]').click()
  const form = page.locator('#exam-itinerary-form')
  await form.locator('[name="start"]').fill('11:00')
  await form.getByRole('button', { name: '保存修改' }).click()
  await expect(page.locator('[data-exam-conflict]')).toHaveCount(0)
  await expect(examCard(page, '媒介史闭卷考')).toContainText('11:00–12:30')

  const third = examCard(page, '统计方法测验')
  await third.locator('[data-exam-delete]').click()
  await expect(page.locator('[data-exam]')).toHaveCount(2)

  await page.reload()
  await itineraryTab.click()
  await expect(page.locator('[data-exam]')).toHaveCount(2)
  await expect(page.locator('[data-exam-conflict]')).toHaveCount(0)
  await expect(examCard(page, '数据素养综合应用考核')).toContainText('校园卡')
  await expect(examCard(page, '数据素养综合应用考核')).toContainText('黑色签字笔')

  await page.locator('nav [data-tab="chat"]').click()
  const homeExam = page.locator('#home-exams')
  await expect(homeExam).toContainText('数据素养综合应用考核')
  await expect(homeExam).toContainText('明理楼 204 教室')
  await expect(homeExam).toContainText('还有 8 天')

  await itineraryTab.click()
  const paginationTitles = Array.from({ length: 14 }, (_, index) => `跨页验证第 ${index + 1} 场考试`)
  for (const [index, title] of paginationTitles.entries()) {
    await addExam(page, {
      title, date: localDateAfter(20 + index), start: '09:00', duration: '90',
      location: '分页验证教室', packing: '分页验证笔',
    })
  }
  await expect(page.locator('.exam-date-group')).toHaveCount(15)
  await page.evaluate(() => {
    window.print = () => { document.documentElement.dataset.printRequested = 'true' }
  })
  await page.locator('#print-exam-itinerary').click()
  await expect(page.locator('html')).toHaveAttribute('data-print-requested', 'true')

  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('#exam-itinerary')).toBeVisible()
  await expect(page.locator('.exam-print-title')).toContainText('个人考试行程单')
  await expect(page.locator('.exam-print-title')).toContainText('由本人登记，仅供个人安排参考')
  await expect(page.locator('#exam-itinerary')).toContainText('明理楼 204 教室')
  await expect(page.locator('#exam-itinerary')).toContainText('黑色签字笔')
  await expect(page.locator('#exam-itinerary-form')).toBeHidden()
  expect(await page.locator('.exam-date-group').first().evaluate((element) => getComputedStyle(element).breakInside)).toBe('avoid')
  const pdf = await page.pdf({
    path: 'test-results/exam-itinerary.pdf', format: 'A4', printBackground: true,
  })
  const pdfSource = Buffer.from(pdf).toString('latin1')
  const pageCount = Number(pdfSource.match(/\/Type\s*\/Pages\b[\s\S]{0,200}?\/Count\s+(\d+)/)?.[1])
  expect(pdfSource.startsWith('%PDF-')).toBe(true)
  expect(pageCount).toBeGreaterThanOrEqual(2)
  expect(pageErrors).toEqual([])

  await page.emulateMedia({ media: 'screen' })
  let remainingExams = await page.locator('[data-exam]').count()
  for (const title of paginationTitles) {
    await examCard(page, title).locator('[data-exam-delete]').click()
    remainingExams -= 1
    await expect(page.locator('[data-exam]')).toHaveCount(remainingExams)
  }
  await expect(page.locator('[data-exam]')).toHaveCount(2)
})

test('个人日历显示考试日期并导出考试事件', async ({ page }) => {
  const examDate = localDateAfter(6)
  const examTitle = `个人日历联动验证-${Date.now()}`

  await page.goto('/')
  await page.locator('nav [data-tab="exam-itinerary"]').click()
  await expect(page.locator('#exam-itinerary')).toBeVisible()
  await expect(page.locator('[data-exam]')).toHaveCount(2)
  await addExam(page, {
    title: examTitle,
    date: examDate,
    start: '13:15',
    duration: '90',
    location: '综合楼 208 教室',
    packing: '校园卡',
  })

  await page.locator('#exam-date-filter').selectOption(examDate)
  await expect(page.locator('#exam-itinerary-list [data-exam]')).toHaveCount(1)
  await expect(page.locator('#exam-itinerary-list [data-exam]')).toContainText(examTitle)
  await page.locator('#exam-date-filter').selectOption('')
  await expect(page.locator('#exam-itinerary-list [data-exam]')).toHaveCount(3)

  await page.goto('/?route=class-timetable')
  const calendarExam = page.locator('#ct-personal-exams [data-calendar-exam]').filter({ hasText: examTitle })
  await expect(calendarExam).toBeVisible()
  await expect(calendarExam).toContainText(examDate)

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const download = await downloadPromise
  const calendar = await readFile(await download.path(), 'utf8')
  const examEvent = calendar.split('BEGIN:VEVENT').map((event) => event.split('END:VEVENT')[0])
    .find((event) => event.includes(examTitle))

  expect(download.suggestedFilename()).toMatch(/\.ics$/)
  expect(examEvent).toBeTruthy()
  expect(examEvent).toMatch(new RegExp(`^DTSTART(?:;[^:]*)?:${examDate.replaceAll('-', '')}(?:T|\\r?$)`, 'm'))

  await page.locator('nav [data-tab="exam-itinerary"]').click()
  await expect(examCard(page, examTitle)).toHaveCount(1)
  await examCard(page, examTitle).locator('[data-exam-delete]').click()
  await expect(page.locator('[data-exam]')).toHaveCount(2)
})
