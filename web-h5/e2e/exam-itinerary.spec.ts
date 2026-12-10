import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const expectSmoke = expect.configure({ timeout: 15_000 })

function dateAfter(page: import('@playwright/test').Page, days: number): Promise<string> {
  return page.evaluate((daysAhead) => {
    const date = new Date()
    date.setDate(date.getDate() + daysAhead)
    const pad = (value: number) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
  }, days)
}

async function fillExam(
  page: import('@playwright/test').Page,
  exam: { title: string; date: string; start: string; location: string; notes: string },
) {
  const form = page.locator('#exam-itinerary-form')
  await form.locator('[name="title"]').fill(exam.title)
  await form.locator('[name="date"]').fill(exam.date)
  await form.locator('[name="start"]').fill(exam.start)
  await form.getByLabel('时长（分钟）').fill('90')
  await form.locator('[name="location"]').fill(exam.location)
  await form.locator('[name="notes"]').fill(exam.notes)
  await form.getByRole('button', { name: /添加考试|保存修改/ }).click()
}

function examCard(page: import('@playwright/test').Page, title: string) {
  return page.locator('[data-exam]').filter({ has: page.locator('h4').getByText(title, { exact: true }) })
}

test('真实后端保存考试，并更新首页倒计时与个人日历', async ({ page }) => {
  test.setTimeout(90_000)
  const title = '考试安排冒烟验收'
  const student = 'exam-smoke'

  await page.goto(`/#student_id=${student}`)
  await expectSmoke(page.locator('#student')).toHaveValue(student)
  const examDate = await dateAfter(page, 8)
  await page.locator('nav [data-tab="exam-itinerary"]').click()
  await expectSmoke(page).toHaveURL(/route=exam-itinerary/)
  await expectSmoke(page.locator('#exam-itinerary')).toBeVisible()
  await expectSmoke(page.locator('#exam-itinerary-list')).toContainText('还没有考试安排')

  await fillExam(page, { title, date: examDate, start: '09:00', location: '明理楼 204', notes: '携带校园卡' })
  await expectSmoke(examCard(page, title)).toContainText('明理楼 204')

  await examCard(page, title).locator('[data-exam-edit]').click()
  await expectSmoke(page.locator('#exam-save')).toHaveText('保存修改')
  await fillExam(page, { title, date: examDate, start: '10:15', location: '明理楼 305', notes: '携带学生证' })
  await expectSmoke(examCard(page, title)).toContainText('10:15–11:45')
  await expectSmoke(examCard(page, title)).toContainText('明理楼 305')
  await expectSmoke(examCard(page, title)).toContainText('携带学生证')

  const temporaryTitle = '待删除考试'
  await fillExam(page, {
    title: temporaryTitle, date: await dateAfter(page, 9), start: '13:00', location: '文澜楼 101', notes: '',
  })
  await expectSmoke(page.locator('[data-exam]')).toHaveCount(2)
  await examCard(page, temporaryTitle).locator('[data-exam-delete]').click()
  await expectSmoke(page.locator('[data-exam]')).toHaveCount(1)

  await page.locator('#exam-date-filter').selectOption(examDate)
  await expectSmoke(page.locator('#exam-itinerary-list [data-exam]')).toHaveCount(1)
  await expectSmoke(page.locator('#exam-itinerary-list')).toContainText(title)

  await page.reload({ waitUntil: 'commit' })
  await expectSmoke(page.locator('[data-exam]')).toHaveCount(1)
  await page.locator('nav [data-tab="chat"]').click()
  await expectSmoke(page.locator('#home-exams')).toContainText(title)
  await expectSmoke(page.locator('#home-exams')).toContainText('还有 8 天')
  await expectSmoke(page.locator('#home-exams')).toContainText('明理楼 305')

  await page.goto(`/?route=class-timetable#student_id=${student}`)
  const calendarExam = page.locator('#ct-personal-exams [data-calendar-exam]').filter({ hasText: title })
  await expectSmoke(calendarExam).toBeVisible()
  await expectSmoke(calendarExam).toContainText(examDate)
  await expectSmoke(page.locator('#ct-personal-exams')).toContainText('携带学生证')

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const download = await downloadPromise
  const calendarPath = await download.path()
  if (!calendarPath) throw new Error('未能读取个人日历文件。')
  const calendar = await readFile(calendarPath, 'utf8')
  const examEvent = calendar.split('BEGIN:VEVENT').find((event) => event.includes(`SUMMARY:${title}`))
  expect(download.suggestedFilename()).toBe('个人课表.ics')
  expect(examEvent).toBeDefined()
  expect(examEvent).toContain('DTSTART:')
  expect(examEvent).toContain('LOCATION:明理楼 305')
  expect(examEvent).toContain('DESCRIPTION:携带学生证')
})
