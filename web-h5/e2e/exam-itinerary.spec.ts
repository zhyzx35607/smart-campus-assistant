import { expect, test } from '@playwright/test'

function dateAfter(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

async function fillExam(
  page: import('@playwright/test').Page,
  exam: { title: string; date: string; start: string; location: string; notes: string },
) {
  const form = page.locator('#exam-itinerary-form')
  await form.locator('[name="title"]').fill(exam.title)
  await form.locator('[name="date"]').fill(exam.date)
  await form.locator('[name="start"]').fill(exam.start)
  await form.locator('[name="duration_minutes"]').fill('90')
  await form.locator('[name="location"]').fill(exam.location)
  await form.locator('[name="notes"]').fill(exam.notes)
  await form.getByRole('button', { name: /添加考试|保存修改/ }).click()
}

function examCard(page: import('@playwright/test').Page, title: string) {
  return page.locator('[data-exam]').filter({ has: page.locator('h4').getByText(title, { exact: true }) })
}

test('真实后端保存考试，并更新首页倒计时与个人日历', async ({ page }) => {
  const title = '考试安排冒烟验收'
  const examDate = dateAfter(8)
  const student = 'exam-smoke'

  await page.goto(`/?route=exam-itinerary#student_id=${student}`)
  await expect(page.locator('#student')).toHaveValue(student)
  await expect(page.locator('#exam-itinerary')).toBeVisible()
  await expect(page.locator('#exam-itinerary-list')).toContainText('还没有考试安排')

  await fillExam(page, { title, date: examDate, start: '09:00', location: '明理楼 204', notes: '携带校园卡' })
  await expect(examCard(page, title)).toContainText('明理楼 204')

  await examCard(page, title).locator('[data-exam-edit]').click()
  await fillExam(page, { title, date: examDate, start: '10:15', location: '明理楼 305', notes: '携带学生证' })
  await expect(examCard(page, title)).toContainText('10:15–11:45')
  await expect(examCard(page, title)).toContainText('明理楼 305')
  await expect(examCard(page, title)).toContainText('携带学生证')

  const temporaryTitle = '待删除考试'
  await fillExam(page, {
    title: temporaryTitle, date: dateAfter(9), start: '13:00', location: '文澜楼 101', notes: '',
  })
  await expect(page.locator('[data-exam]')).toHaveCount(2)
  await examCard(page, temporaryTitle).locator('[data-exam-delete]').click()
  await expect(page.locator('[data-exam]')).toHaveCount(1)

  await page.locator('#exam-date-filter').selectOption(examDate)
  await expect(page.locator('#exam-itinerary-list [data-exam]')).toHaveCount(1)
  await expect(page.locator('#exam-itinerary-list')).toContainText(title)

  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(page.locator('[data-exam]')).toHaveCount(1)
  await page.locator('nav [data-tab="chat"]').click()
  await expect(page.locator('#home-exams')).toContainText(title)
  await expect(page.locator('#home-exams')).toContainText('还有 8 天')
  await expect(page.locator('#home-exams')).toContainText('明理楼 305')

  await page.goto(`/?route=class-timetable#student_id=${student}`)
  const calendarExam = page.locator('#ct-personal-exams [data-calendar-exam]').filter({ hasText: title })
  await expect(calendarExam).toBeVisible()
  await expect(calendarExam).toContainText(examDate)
  await expect(calendarExam).toContainText('携带学生证')
})
