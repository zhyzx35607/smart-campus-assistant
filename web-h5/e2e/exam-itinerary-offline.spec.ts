import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

function dateAfter(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

test('离线保存的考试在刷新后显示首页倒计时并导出到个人日历', async ({ page }) => {
  const student = 'offline-exam-smoke'
  const title = '离线考试日历冒烟验收'
  const examDate = dateAfter(8)
  const calendarDate = examDate.replaceAll('-', '')

  await page.goto(`/?route=exam-itinerary#student_id=${student}`)
  await expect(page.locator('#student')).toHaveValue(student)
  const form = page.locator('#exam-itinerary-form')
  await form.locator('[name="title"]').fill(title)
  await form.locator('[name="date"]').fill(examDate)
  await form.locator('[name="start"]').fill('09:00')
  await form.locator('[name="duration_minutes"]').fill('90')
  await form.locator('[name="location"]').fill('明理楼 204')
  await form.locator('[name="notes"]').fill('携带校园卡')
  await form.getByRole('button', { name: '添加考试' }).click()
  await expect(page.locator('#exam-itinerary-list')).toContainText(title)

  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(page.locator('#exam-itinerary-list')).toContainText(title)

  await page.goto(`/#student_id=${student}`)
  await expect(page.locator('#home-exams')).toContainText(title)
  await expect(page.locator('#home-exams')).toContainText('还有 8 天')
  await expect(page.locator('#home-exams')).toContainText('明理楼 204')

  await page.goto(`/?route=class-timetable#student_id=${student}`)
  const calendarExam = page.locator('#ct-personal-exams [data-calendar-exam]').filter({ hasText: title })
  await expect(calendarExam).toBeVisible()
  await expect(calendarExam).toContainText(examDate)
  await expect(calendarExam).toContainText('携带校园卡')

  const exportButton = page.locator('#ct-export')
  await expect(exportButton).toBeEnabled()
  const downloadPromise = page.waitForEvent('download')
  await exportButton.click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('个人课表.ics')
  const contents = await readFile((await download.path())!, 'utf8')
  expect(contents).toContain(`DTSTART:${calendarDate}T`)
  expect(contents).toContain(`SUMMARY:${title}`)
  expect(contents).toContain('LOCATION:明理楼 204')
})
