import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import type { Locator, Page } from '@playwright/test'

function localDateAfter(days: number): string {
  const value = new Date()
  value.setDate(value.getDate() + days)
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

async function createPlan(page: Page, examDate: string, chapters: string[], minutesPerDay: number) {
  const plans = page.locator('[data-review-plan-card]')
  const previousCount = await plans.count()
  const form = page.locator('#review-create-form')
  await form.locator('[name="course"]').selectOption({ label: '数据素养' })
  await form.locator('[name="exam_date"]').fill(examDate)
  await form.locator('[name="chapters"]').fill(chapters.join('\n'))
  for (const input of await form.locator('[name="availability"]').all()) {
    await input.fill(String(minutesPerDay))
  }
  const planCreated = page.waitForResponse((response) =>
    response.request().method() === 'POST' && response.url().endsWith('/api/exam-study-plans'),
  )
  await form.getByRole('button', { name: '生成复习计划' }).click()
  expect((await planCreated).status()).toBe(201)
  await expect(plans).toHaveCount(previousCount + 1)
}

async function expectDaysWithinCapacity(plan: Locator) {
  const dayLabels = await plan.locator('.review-days > span').allTextContents()
  for (const label of dayLabels) {
    const date = label.match(/\d{4}-\d{2}-\d{2}/)?.[0]
    const amounts = label.match(/(\d+) 分钟 \/ 可用 (\d+) 分钟/)
    expect(date).toBeTruthy()
    expect(amounts).toBeTruthy()
    expect(Number(amounts?.[1])).toBeLessThanOrEqual(Number(amounts?.[2]))
  }
}

async function expectTasksBeforeExam(plan: Locator, examDate: string) {
  const dates = await plan.locator('[data-review-date]').evaluateAll((inputs) =>
    inputs.map((input) => (input as HTMLInputElement).value).filter(Boolean),
  )
  expect(dates.length).toBeGreaterThan(0)
  expect(dates.every((date) => date < examDate)).toBe(true)
}

async function openExamReview(page: Page, expectedPlans: number) {
  await page.waitForLoadState('networkidle')
  const tab = page.locator('nav [data-tab="exam-review"]')
  await expect(tab).toBeVisible()
  await expect(tab).toBeEnabled()
  await tab.scrollIntoViewIfNeeded()
  const plansLoaded = page.waitForResponse((response) =>
    response.request().method() === 'GET' && response.url().includes('/api/exam-study-plans?'),
  )
  const coursesLoaded = page.waitForResponse((response) =>
    response.request().method() === 'POST' && response.url().endsWith('/api/tools/query_course_schedule'),
  )
  await tab.click()
  const [plansResponse, coursesResponse] = await Promise.all([plansLoaded, coursesLoaded])
  await Promise.all([plansResponse.finished(), coursesResponse.finished()])
  await expect(page.locator('#exam-review')).toBeVisible()
  await expect(page.locator('#exam-review-app [data-review-plan-card]')).toHaveCount(expectedPlans)
}

test('学生创建、完成并重排考试复习计划', async ({ page }) => {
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

  await page.goto('/')
  await openExamReview(page, 0)
  await expect(page.locator('#review-create-form [name="course"]')).toContainText('数据素养')

  const firstExam = localDateAfter(6)
  await createPlan(page, firstExam, ['第一章函数，60', '第二章导数，60'], 120)
  const firstPlan = page.locator('[data-review-plan-card]').filter({ hasText: firstExam })
  await expect(firstPlan).toContainText(firstExam)
  await expect(firstPlan.locator('[data-review-task]')).toHaveCount(2)
  await expectDaysWithinCapacity(firstPlan)
  await expectTasksBeforeExam(firstPlan, firstExam)

  const secondExam = localDateAfter(12)
  await createPlan(page, secondExam, ['积分，75'], 30)
  const secondPlan = page.locator('[data-review-plan-card]').filter({ hasText: secondExam })
  await expect(secondPlan).toContainText(secondExam)
  await expectDaysWithinCapacity(secondPlan)
  await expectTasksBeforeExam(secondPlan, secondExam)

  const secondPlanId = await secondPlan.getAttribute('data-review-plan-card')
  const secondPlanTask = secondPlan.locator('[data-review-task]').first()
  const secondPlanTaskId = await secondPlanTask.getAttribute('data-review-task')
  const secondPlanTaskDate = await secondPlanTask.locator('[data-review-date]').inputValue()
  const secondPlanTaskMinutes = (await secondPlanTask.locator('small').textContent())?.match(/(\d+) 分钟/)?.[1]
  expect(secondPlanId).toBeTruthy()
  expect(secondPlanTaskId).toBeTruthy()
  expect(secondPlanTaskDate).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  expect(secondPlanTaskMinutes).toBeTruthy()
  const homeTab = page.locator('nav [data-tab="chat"]')
  await homeTab.click()
  await expect(page.locator('#chat')).toBeVisible()
  const homeCountdown = page.locator(`#home-exams [data-home-review-plan="${secondPlanId}"]`)
  await expect(homeCountdown).toContainText(secondExam)

  await expect(page.locator('#today-review-list')).toContainText('积分')
  await expect(page.locator('#today-review-list')).toContainText(localDateAfter(1))
  const homeReviewTask = page.locator(`#today-review-list [data-home-review-complete="${secondPlanTaskId}"][data-review-plan="${secondPlanId}"]`)
  await expect(homeReviewTask).toBeVisible()
  const homeTaskId = await homeReviewTask.getAttribute('data-home-review-complete')
  const homeTaskUpdated = page.waitForResponse((response) =>
    response.request().method() === 'PATCH' && response.url().endsWith(`/api/exam-study-plans/${secondPlanId}/tasks/${homeTaskId}`),
  )
  await homeReviewTask.check()
  expect((await homeTaskUpdated).status()).toBe(200)
  await expect(homeReviewTask).toBeChecked()

  await openExamReview(page, 2)
  const refreshedSecondPlan = page.locator(`[data-review-plan-card="${secondPlanId}"]`)
  await expect(refreshedSecondPlan.locator(`[data-review-complete="${homeTaskId}"]`)).toBeChecked()

  const exportResponse = page.waitForResponse((response) =>
    response.request().method() === 'GET' && response.url().includes(`/api/exam-study-plans/${secondPlanId}/export?`),
  )
  const downloadPromise = page.waitForEvent('download')
  await refreshedSecondPlan.locator(`[data-review-export="${secondPlanId}"]`).click()
  const [exportedResponse, download] = await Promise.all([exportResponse, downloadPromise])
  expect(exportedResponse.status()).toBe(200)
  await expect(refreshedSecondPlan.locator(`[data-review-export="${secondPlanId}"]`)).toBeEnabled()
  expect((await exportedResponse.allHeaders())['content-disposition']).toContain(`exam-study-plan-${secondPlanId}.ics`)
  expect(download.suggestedFilename()).toBe(`exam-study-plan-${secondPlanId}.ics`)
  const downloadPath = await download.path()
  if (!downloadPath) throw new Error('未能读取考试复习计划日历文件。')
  const calendar = await readFile(downloadPath, 'utf8')
  expect(calendar).toContain(`SUMMARY:数据素养 考试`)
  expect(calendar).toContain(`DTSTART;VALUE=DATE:${secondExam.replaceAll('-', '')}`)
  expect(calendar).toContain('SUMMARY:复习：积分')
  expect(calendar).toContain(`DTSTART;VALUE=DATE:${secondPlanTaskDate.replaceAll('-', '')}`)
  expect(calendar).toContain(`DESCRIPTION:预计用时：${secondPlanTaskMinutes} 分钟\\n已完成`)

  await createPlan(page, localDateAfter(2), ['综合复习，120'], 0)
  const shortfallPlan = page.locator('[data-review-plan-card]').filter({ hasText: '还有 120 分钟无法安排' })
  await expect(shortfallPlan).toBeVisible()

  const firstPlanId = await firstPlan.getAttribute('data-review-plan-card')
  const completedInput = firstPlan.locator('[data-review-complete]').first()
  const completedTaskId = await completedInput.getAttribute('data-review-complete')
  await completedInput.check()
  await expect(firstPlan.locator('[data-review-complete]').first()).toBeChecked()

  const pendingTaskCard = firstPlan.locator('article[data-review-task]:has(input[data-review-complete]:not(:checked))').first()
  const pendingInput = pendingTaskCard.locator('[data-review-complete]')
  const pendingTaskId = await pendingInput.getAttribute('data-review-complete')
  const yesterday = localDateAfter(-1)
  const expired = await page.request.patch(
    `http://127.0.0.1:${process.env.CAMPUS_API_PORT ?? '8000'}/api/exam-study-plans/${firstPlanId}/tasks/${pendingTaskId}/date`,
    { data: { student_id: 'demo-001', scheduled_date: yesterday } },
  )
  expect(expired.ok()).toBe(true)

  await page.reload()
  await openExamReview(page, 3)
  const persistedPlan = page.locator(`[data-review-plan-card="${firstPlanId}"]`)
  await expect(persistedPlan).toBeVisible()
  await expect(persistedPlan.locator(`[data-review-complete="${completedTaskId}"]`)).toBeChecked()
  const pendingDate = persistedPlan.locator(`[data-review-task="${pendingTaskId}"] [data-review-date]`)
  await expect(pendingDate).toHaveValue(yesterday)
  const reschedule = persistedPlan.locator('[data-review-reschedule]')
  await expect(reschedule).toBeVisible()
  await expect(reschedule).toBeEnabled()
  await reschedule.scrollIntoViewIfNeeded()
  await reschedule.click()
  await expect(page.locator('#review-feedback')).toContainText('未完成任务已重新安排')
  await expect(persistedPlan.locator(`[data-review-complete="${completedTaskId}"]`)).toBeChecked()
  const pendingAfterReschedule = persistedPlan.locator('article[data-review-task]:has(input[data-review-complete]:not(:checked))')
  await expect(pendingAfterReschedule.locator('[data-review-date]')).toHaveValue(localDateAfter(0))

  await page.reload()
  await openExamReview(page, 3)
  const finalPlan = page.locator(`[data-review-plan-card="${firstPlanId}"]`)
  await expect(finalPlan.locator(`[data-review-complete="${completedTaskId}"]`)).toBeChecked()
  await expect(finalPlan).toContainText('已完成')
  await expect(page.locator('#exam-review-app [data-review-plan-card]').filter({ hasText: '还有 120 分钟无法安排' })).toBeVisible()
  await page.locator('nav [data-tab="chat"]').click()
  await expect(page.locator('#chat')).toBeVisible()
  await expect(page.locator('#today-review-list')).toContainText('已完成')
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(serverErrors).toEqual([])
})
