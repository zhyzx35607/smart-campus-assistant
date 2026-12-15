import { chromium, expect, test } from '@playwright/test'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const fixtureDirectory = mkdtempSync(join(tmpdir(), 'course-files-smoke-'))
const localFilePath = join(fixtureDirectory, '课程资料实跑-讲义.txt')
const fileContent = 'COURSE-FILE-E2E-CONTENT\n'
const browserProfile = join(fixtureDirectory, 'browser-profile')

writeFileSync(localFilePath, fileContent)

let persistentContext: Awaited<ReturnType<typeof chromium.launchPersistentContext>> | undefined
let assignmentId: string | null = null

test.afterEach(async ({ request }) => {
  await persistentContext?.close()
  persistentContext = undefined
  if (assignmentId) {
    const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
    const response = await request.delete(`http://127.0.0.1:${apiPort}/api/coursework/${assignmentId}?student_id=demo-001`)
    expect(response.ok()).toBe(true)
    assignmentId = null
  }
})

test.afterAll(() => rmSync(fixtureDirectory, { recursive: true, force: true }))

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

test('真实本地课程资料重启后保留并可从课程和作业打开', async ({}, testInfo) => {
  const pageErrors: string[] = []
  const baseURL = String(testInfo.project.use.baseURL)
  const timezoneId = String(testInfo.project.use.timezoneId)
  const openBrowser = () => chromium.launchPersistentContext(browserProfile, {
    acceptDownloads: true,
    headless: true,
    timezoneId,
  })

  persistentContext = await openBrowser()
  let page = persistentContext.pages()[0] ?? await persistentContext.newPage()
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await page.goto(`${baseURL}/?route=coursework`)

  const assignmentTitle = `课程资料实跑-${Date.now()}`
  const assignmentForm = page.locator('#coursework-form')
  await assignmentForm.locator('[name="course"]').selectOption({ label: '数据素养' })
  await assignmentForm.locator('[name="title"]').fill(assignmentTitle)
  await assignmentForm.locator('[name="due_at"]').fill(await localDateTime(page, 5))
  await assignmentForm.locator('[name="notes"]').fill('课程资料关联实跑')
  await assignmentForm.locator('#coursework-save').click()
  await expect(page.locator('#coursework [data-coursework-feedback]'))
    .toContainText('作业已保存。', { timeout: 15_000 })
  const assignment = page.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
  assignmentId = await assignment.getAttribute('data-coursework')
  expect(assignmentId).toBeTruthy()

  await page.locator('nav [data-tab="class-calendar"]').click()
  const dataLiteracyCourse = page.locator('#ct-personal-courses [data-ct-course-files="数据素养"]')
  await expect(dataLiteracyCourse).toBeVisible()
  await dataLiteracyCourse.click()
  await expect(page.locator('#course-files')).toBeVisible()
  await expect(page.locator('#course-files-course')).toHaveValue('数据素养')
  await page.locator('#course-files-course').selectOption({ label: '数据素养' })
  const upload = page.locator('#course-files-form')
  await upload.locator('[name="file"]').setInputFiles(localFilePath)
  await upload.locator('[name="kind"]').selectOption({ label: '讲义' })
  await upload.locator('[name="note"]').fill('第二章重点')
  await upload.getByRole('button', { name: '添加资料' }).click()

  const files = page.locator('#course-files-list [data-course-file]')
  const file = files.filter({ hasText: '课程资料实跑-讲义.txt' })
  await expect(file).toContainText('讲义')
  await expect(file).toContainText('第二章重点')
  const fileId = await file.getAttribute('data-course-file')
  expect(fileId).toBeTruthy()

  await page.locator('nav [data-tab="coursework"]').click()
  const fileDetails = assignment.locator('[data-coursework-files]')
  await fileDetails.locator('summary').click()
  await fileDetails.locator(`[data-coursework-file-select="${fileId}"]`).check()
  await fileDetails.locator('[data-coursework-file-save]').click()
  await expect(page.locator('#coursework [data-coursework-feedback]')).toContainText('课程资料关联已保存。')

  await persistentContext.close()
  persistentContext = await openBrowser()
  page = persistentContext.pages()[0] ?? await persistentContext.newPage()
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await page.goto(`${baseURL}/?route=coursework`)

  await page.locator('nav [data-tab="class-calendar"]').click()
  await page.locator('#ct-personal-courses [data-ct-course-files="数据素养"]').click()
  await expect(page.locator('#course-files')).toBeVisible()
  await page.locator('#course-files-course').selectOption({ label: '数据素养' })
  const filesAfterRestart = page.locator('#course-files-list [data-course-file]')
  const savedFileAfterRestart = filesAfterRestart.filter({ hasText: '课程资料实跑-讲义.txt' })
  await expect(savedFileAfterRestart).toContainText('讲义')
  await expect(savedFileAfterRestart).toContainText('第二章重点')
  await expect(await downloadText(page, savedFileAfterRestart.locator('[data-course-file-open]'))).toBe(fileContent)

  await page.locator('nav [data-tab="coursework"]').click()
  const assignmentAfterRestart = page.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
  const fileDetailsAfterRestart = assignmentAfterRestart.locator('[data-coursework-files]')
  await expect(fileDetailsAfterRestart.locator('summary')).toContainText('关联课程资料（1）')
  await fileDetailsAfterRestart.locator('summary').click()
  await expect(fileDetailsAfterRestart.locator(`[data-course-file-open="${fileId}"]`)).toBeVisible()
  await expect(await downloadText(page, fileDetailsAfterRestart.locator(`[data-course-file-open="${fileId}"]`)))
    .toBe(fileContent)

  expect(pageErrors).toEqual([])
})
