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
  exam: { title: string; date: string; start: string; location: string; notes: string; course?: string },
) {
  const form = page.locator('#exam-itinerary-form')
  if (exam.course) await form.locator('[name="course"]').selectOption({ label: exam.course })
  await form.locator('[name="title"]').fill(exam.title)
  await form.locator('[name="date"]').fill(exam.date)
  await form.locator('[name="start"]').fill(exam.start)
  await form.getByLabel('时长（分钟）').fill('90')
  await form.locator('[name="location"]').fill(exam.location)
  await form.locator('[name="notes"]').fill(exam.notes)
  await form.getByRole('button', { name: /添加考试|保存修改/ }).click()
}

async function downloadText(
  page: import('@playwright/test').Page,
  button: import('@playwright/test').Locator,
): Promise<string> {
  const downloadPromise = page.waitForEvent('download')
  await button.click()
  const download = await downloadPromise
  const stream = await download.createReadStream()
  if (!stream) throw new Error('无法读取课程资料文件。')
  const chunks: Buffer[] = []
  for await (const chunk of stream) chunks.push(Buffer.from(chunk))
  return Buffer.concat(chunks).toString('utf8')
}

function examCard(page: import('@playwright/test').Page, title: string) {
  return page.locator('[data-exam]').filter({ has: page.locator('h4').getByText(title, { exact: true }) })
}

test('真实后端保存考试，并更新首页倒计时与个人日历', async ({ page }) => {
  test.setTimeout(90_000)
  const title = '数据素养期末考试'
  const student = 'demo-001'
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto(`/#student_id=${student}`)
  await expectSmoke(page.locator('#student')).toHaveValue(student)
  const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
  const scheduleResponse = await page.request.post(`http://127.0.0.1:${apiPort}/api/tools/query_course_schedule`, {
    data: { student_id: student, kind: 'course' },
  })
  expect(scheduleResponse.ok()).toBe(true)
  const schedule = await scheduleResponse.json() as { items: Array<{ title: string }> }
  expect(schedule.items.some((item) => item.title === '数据素养')).toBe(true)

  const fileContent = 'DATA-LITERACY-REAL-COURSE-EXAM-SMOKE\n'
  await page.locator('nav [data-tab="course-files"]').click()
  await expectSmoke(page.locator('#course-files')).toBeVisible()
  const courseSelect = page.locator('#course-files-course')
  await expectSmoke(courseSelect).toContainText('数据素养')
  await courseSelect.selectOption({ label: '数据素养' })
  const fileForm = page.locator('#course-files-form')
  await fileForm.locator('[name="file"]').setInputFiles({
    name: '数据素养-期末复习讲义.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from(fileContent),
  })
  await fileForm.locator('[name="kind"]').selectOption({ label: '讲义' })
  await fileForm.locator('[name="note"]').fill('期末复习重点')
  await fileForm.getByRole('button', { name: '添加资料' }).click()
  const uploadedFile = page.locator('#course-files-list [data-course-file]')
    .filter({ hasText: '数据素养-期末复习讲义.txt' })
  await expectSmoke(uploadedFile).toContainText('期末复习重点')

  const examDate = await dateAfter(page, 8)
  await page.locator('nav [data-tab="exam-itinerary"]').click()
  await expectSmoke(page).toHaveURL(/route=exam-itinerary/)
  await expectSmoke(page.locator('#exam-itinerary')).toBeVisible()
  await expectSmoke(page.locator('#exam-itinerary-list')).toContainText('还没有考试安排')
  await expectSmoke(page.locator('#exam-course')).toContainText('数据素养')

  await fillExam(page, {
    title, course: '数据素养', date: examDate, start: '09:00', location: '明理楼 204', notes: '携带校园卡',
  })
  await expectSmoke(examCard(page, title)).toContainText('明理楼 204')
  await expectSmoke(examCard(page, title)).toContainText('数据素养')

  await examCard(page, title).locator('[data-exam-edit]').click()
  await expectSmoke(page.locator('#exam-save')).toHaveText('保存修改')
  await fillExam(page, {
    title, course: '数据素养', date: examDate, start: '10:15', location: '明理楼 305', notes: '携带学生证',
  })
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
  const homeExam = page.locator('#home-exams [data-home-exam]').filter({ hasText: title })
  await expectSmoke(homeExam).toContainText('还有 8 天')
  await expectSmoke(homeExam).toContainText('数据素养')
  await expectSmoke(homeExam).toContainText('明理楼 305')
  await expectSmoke(homeExam.locator('dd').first()).toContainText(`${Number(examDate.slice(5, 7))}月${Number(examDate.slice(8, 10))}日`)
  await expectSmoke(homeExam.locator('dd').first()).toContainText('10:15–11:45')
  await homeExam.locator('[data-open-exam-files][data-course="数据素养"]').click()
  await expectSmoke(page.locator('#course-files')).toBeVisible()
  await expectSmoke(page.locator('#course-files-course')).toHaveValue('数据素养')
  const openedFile = page.locator('#course-files-list [data-course-file]')
    .filter({ hasText: '数据素养-期末复习讲义.txt' })
  await expectSmoke(openedFile).toContainText('期末复习重点')
  await expect(await downloadText(page, openedFile.locator('[data-course-file-open]'))).toBe(fileContent)

  await page.goto(`/?route=class-timetable#student_id=${student}`)
  const calendarExam = page.locator('#ct-personal-exams [data-calendar-exam]').filter({ hasText: title })
  await expectSmoke(calendarExam).toBeVisible()
  await expectSmoke(calendarExam).toContainText(examDate)
  await expectSmoke(page.locator('#ct-personal-exams')).toContainText('携带学生证')

  await page.locator('#ct-export-start').fill(examDate)
  await page.locator('#ct-export-end').fill(examDate)
  await page.locator('#ct-preview').click()
  await expectSmoke(page.locator('#ct-preview-status')).toContainText('课程预览已更新')

  const downloadPromise = page.waitForEvent('download')
  await page.locator('#ct-export').click()
  const download = await downloadPromise
  const calendarPath = await download.path()
  if (!calendarPath) throw new Error('未能读取个人日历文件。')
  const calendar = await readFile(calendarPath, 'utf8')
  const examEvent = calendar.split('BEGIN:VEVENT').find((event) => event.includes(`SUMMARY:${title}`))
  expect(download.suggestedFilename()).toBe(`个人课表-${examDate}-${examDate}.ics`)
  expect(examEvent).toBeDefined()
  expect(examEvent).toContain('DTSTART:')
  expect(examEvent).toContain('LOCATION:明理楼 305')
  expect(examEvent).toContain('DESCRIPTION:数据素养\\n携带学生证')
  expect(pageErrors).toEqual([])
})
