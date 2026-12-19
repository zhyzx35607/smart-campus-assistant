import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test('离线保存的考试在刷新后显示首页倒计时并导出到个人日历', async ({ page }) => {
  const student = 'offline-exam-smoke'
  const title = '离线考试日历冒烟验收'

  await page.goto(`/?route=exam-itinerary#student_id=${student}`)
  await expect(page.locator('#student')).toHaveValue(student)
  const examDate = await page.evaluate(() => {
    const date = new Date()
    date.setDate(date.getDate() + 8)
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
  })
  const calendarStart = await page.evaluate((date) => {
    const start = new Date(`${date}T09:00:00`)
    return start.toISOString().replace(/[-:]/g, '').replace('.000', '')
  }, examDate)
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
  await exportButton.click()
  await expect(page.locator('#ct-personal-export-status')).toContainText('已准备')
  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export-download').click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('个人课表.ics')
  const contents = await readFile((await download.path())!, 'utf8')
  expect(contents).toContain(`DTSTART:${calendarStart}`)
  expect(contents).toContain(`SUMMARY:${title}`)
  expect(contents).toContain('LOCATION:明理楼 204')
})
