import { expect, test } from '@playwright/test'

test('学生查看课表空档、保存自习并在编辑时收到课程冲突提示', async ({ page }) => {
  const pageErrors: string[] = []
  const apiStarted = new Map<string, number>()
  page.on('request', (request) => {
    if (!request.url().includes('/api/study-gap-plans')) return
    const key = `${request.method()} ${request.url()}`
    apiStarted.set(key, Date.now())
    console.log(`[study-gap] start ${key}`)
  })
  page.on('requestfinished', (request) => {
    if (!request.url().includes('/api/study-gap-plans')) return
    const key = `${request.method()} ${request.url()}`
    console.log(`[study-gap] finished ${key} in ${Date.now() - (apiStarted.get(key) ?? Date.now())}ms`)
  })
  page.on('requestfailed', (request) => {
    if (!request.url().includes('/api/study-gap-plans')) return
    console.log(`[study-gap] failed ${request.method()} ${request.url()}: ${request.failure()?.errorText}`)
  })
  page.on('response', async (response) => {
    if (!response.url().includes('/api/study-gap-plans')) return
    console.log(`[study-gap] response ${response.request().method()} ${response.status()} ${response.url()} ${await response.text()}`)
  })
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/')
  await page.locator('#student').fill('demo-001')
  const plannerTab = page.locator('[data-tab="planner"]')
  await plannerTab.click()

  const weekStart = page.locator('#week-start')
  await weekStart.fill('2026-12-14')
  const days = page.locator('#study-gap-days')
  const monday = days.locator('[data-study-date="2026-12-14"]')
  await expect(monday).toContainText('数据素养')
  await expect(monday).toContainText('09:00')
  await expect(monday).toContainText('10:30')

  const freeSlot = monday.locator('[data-add-free-slot]').first()
  await expect(freeSlot).toBeVisible()
  const form = page.locator('#study-session-form')
  await freeSlot.click()
  await form.locator('[name="task"]').fill('完成算法习题')
  await form.getByRole('button', { name: '保存计划' }).click()

  await page.waitForTimeout(5200)
  const persisted = await page.request.get('http://127.0.0.1:8481/api/study-gap-plans?student_id=demo-001&start_date=2026-12-14&end_date=2026-12-20')
  console.log(`[study-gap] direct GET ${persisted.status()} ${await persisted.text()}`)
  console.log(`[study-gap] status DOM: ${await page.locator('#study-gap-status').innerText()}`)
  console.log(`[study-gap] days DOM: ${await page.locator('#study-gap-days').innerHTML()}`)

  const savedPlan = page.locator('[data-study-session]').filter({ hasText: '完成算法习题' })
  await expect(savedPlan).toBeVisible()
  const planId = await savedPlan.getAttribute('data-study-session')
  expect(planId).toBeTruthy()

  await page.reload()
  await page.locator('[data-tab="planner"]').click()
  await page.locator('#week-start').fill('2026-12-14')
  const persistedPlan = page.locator(`[data-study-session="${planId}"]`)
  await expect(persistedPlan).toContainText('完成算法习题')

  await persistedPlan.locator('[data-edit-study-session]').click()
  await form.locator('[name="start"]').fill('09:30')
  await form.locator('[name="end"]').fill('10:00')
  await form.getByRole('button', { name: '保存修改' }).click()
  await expect(page.locator('#study-session-conflict')).toContainText('数据素养')
  await expect(page.locator('#study-session-conflict')).toContainText('冲突')
  expect(pageErrors).toEqual([])
})
