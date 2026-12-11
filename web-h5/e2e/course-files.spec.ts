import { expect, test } from '@playwright/test'

async function localDateTime(
  page: import('@playwright/test').Page,
  daysFromToday: number,
): Promise<string> {
  return page.evaluate(({ daysFromToday }) => {
    const date = new Date()
    date.setDate(date.getDate() + daysFromToday)
    date.setHours(23, 59, 0, 0)
    const pad = (value: number) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
  }, { daysFromToday })
}

async function downloadText(
  page: import('@playwright/test').Page,
  button: import('@playwright/test').Locator,
): Promise<string> {
  const downloadPromise = page.waitForEvent('download')
  await button.click()
  const download = await downloadPromise
  const stream = await download.createReadStream()
  expect(stream).not.toBeNull()
  const chunks: Buffer[] = []
  for await (const chunk of stream!) chunks.push(Buffer.from(chunk))
  return Buffer.concat(chunks).toString('utf8')
}

test('课程资料在重载后保留，并可从课程和作业打开', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/?route=coursework')
  const assignmentTitle = `课程资料实跑-${Date.now()}`
  const assignmentForm = page.locator('#coursework-form')
  await assignmentForm.locator('[name="course"]').selectOption({ label: '数据素养' })
  await assignmentForm.locator('[name="title"]').fill(assignmentTitle)
  await assignmentForm.locator('[name="due_at"]').fill(await localDateTime(page, 5))
  await assignmentForm.locator('[name="notes"]').fill('核对课程资料关联与重载后的文件读取')
  await assignmentForm.locator('#coursework-save').click()
  const assignment = page.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
  await expect(assignment).toBeVisible()

  await page.locator('nav [data-tab="course-files"]').click()
  await expect(page.locator('#course-files')).toBeVisible()
  await page.locator('#course-files-course').selectOption({ label: '数据素养' })

  const lectureName = '课程资料实跑-讲义.txt'
  const attachmentName = '课程资料实跑-作业附件.txt'
  const lectureContent = 'LECTURE-FILE-E2E-CONTENT\n'
  const attachmentContent = 'ATTACHMENT-FILE-E2E-CONTENT\n'
  const upload = page.locator('#course-files-form')
  await upload.locator('[name="file"]').setInputFiles({
    name: lectureName,
    mimeType: 'text/plain',
    buffer: Buffer.from(lectureContent),
  })
  await upload.locator('[name="kind"]').selectOption({ label: '讲义' })
  await upload.locator('[name="note"]').fill('第二章重点')
  await upload.getByRole('button', { name: '添加资料' }).click()

  await upload.locator('[name="file"]').setInputFiles({
    name: attachmentName,
    mimeType: 'text/plain',
    buffer: Buffer.from(attachmentContent),
  })
  await upload.locator('[name="kind"]').selectOption({ label: '作业附件' })
  await upload.locator('[name="note"]').fill('实验数据模板')
  await upload.getByRole('button', { name: '添加资料' }).click()

  const files = page.locator('#course-files-list [data-course-file]')
  await expect(files).toHaveCount(2)
  const lecture = files.filter({ hasText: lectureName })
  const attachment = files.filter({ hasText: attachmentName })
  await expect(lecture).toContainText('讲义')
  await expect(lecture).toContainText('第二章重点')
  await expect(attachment).toContainText('作业附件')
  await expect(attachment).toContainText('实验数据模板')
  const lectureId = await lecture.getAttribute('data-course-file')
  const attachmentId = await attachment.getAttribute('data-course-file')
  expect(lectureId).toBeTruthy()
  expect(attachmentId).toBeTruthy()

  await page.locator('nav [data-tab="coursework"]').click()
  const currentAssignment = page.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
  const fileDetails = currentAssignment.locator('[data-coursework-files]')
  await fileDetails.locator(`[data-coursework-file-select="${lectureId}"]`).check()
  await fileDetails.locator(`[data-coursework-file-select="${attachmentId}"]`).check()
  await fileDetails.locator('[data-coursework-file-save]').click()
  await expect(fileDetails.locator(`[data-course-file-open="${lectureId}"]`)).toBeVisible()
  await expect(fileDetails.locator(`[data-course-file-open="${attachmentId}"]`)).toBeVisible()

  await page.reload()
  await page.locator('nav [data-tab="course-files"]').click()
  const filesAfterReload = page.locator('#course-files-list [data-course-file]')
  await expect(filesAfterReload.filter({ hasText: lectureName })).toBeVisible()
  await expect(filesAfterReload.filter({ hasText: attachmentName })).toBeVisible()
  await expect(await downloadText(page, filesAfterReload.filter({ hasText: lectureName }).locator('[data-course-file-open]')))
    .toBe(lectureContent)

  await page.locator('nav [data-tab="coursework"]').click()
  const assignmentAfterReload = page.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
  const linkedFilesAfterReload = assignmentAfterReload.locator('[data-coursework-files]')
  await expect(linkedFilesAfterReload.locator(`[data-course-file-open="${attachmentId}"]`)).toBeVisible()
  await expect(await downloadText(page, linkedFilesAfterReload.locator(`[data-course-file-open="${attachmentId}"]`)))
    .toBe(attachmentContent)

  expect(pageErrors).toEqual([])
})
