import { expect, test } from '@playwright/test'

test('学生查看课表空档、保存自习并在编辑时收到课程冲突提示', async ({ page }) => {
  const pageErrors: string[] = []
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

  await page.locator('#study-gap-range').selectOption('day')
  await page.locator('#week-start').fill('2026-12-16')
  const wednesday = days.locator('[data-study-date="2026-12-16"]')
  await expect(wednesday).toContainText('星图设计')
  await expect(days.locator('[data-study-date]')).toHaveCount(1)

  await page.locator('#study-gap-range').selectOption('week')
  await expect(days.locator('[data-study-date]')).toHaveCount(7)
  await expect(monday).toContainText('数据素养')

  const postClassGap = monday.locator('.study-gap-free-slot').filter({ hasText: '10:30–22:00' })
  await expect(postClassGap).toBeVisible()
  const freeSlot = postClassGap.locator('[data-add-free-slot]')
  const form = page.locator('#study-session-form')
  await freeSlot.click()
  await expect(form.locator('[name="date"]')).toHaveValue('2026-12-14')
  await expect(form.locator('[name="start"]')).toHaveValue('10:30')
  await expect(form.locator('[name="end"]')).toHaveValue('22:00')
  await form.locator('[name="task"]').fill('完成算法习题')
  await form.getByRole('button', { name: '保存计划' }).click()

  const savedPlan = page.locator('[data-study-session]').filter({ hasText: '完成算法习题' })
  await expect(savedPlan).toBeVisible()
  await expect(savedPlan.locator('time')).toHaveText('10:30–22:00')
  const planId = await savedPlan.getAttribute('data-study-session')
  expect(planId).toBeTruthy()

  await page.reload({ waitUntil: 'commit' })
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
  await expect(persistedPlan.locator('time')).toHaveText('09:30–10:00')

  await persistedPlan.locator('[data-edit-study-session]').click()
  await expect(form.locator('[name="start"]')).toHaveValue('09:30')
  await form.locator('[name="start"]').fill('10:30')
  await form.locator('[name="end"]').fill('11:30')
  await form.getByRole('button', { name: '保存修改' }).click()
  await expect(page.locator('#study-session-conflict')).toBeEmpty()
  await expect(persistedPlan.locator('time')).toHaveText('10:30–11:30')

  await page.reload({ waitUntil: 'commit' })
  await page.locator('[data-tab="planner"]').click()
  await page.locator('#week-start').fill('2026-12-14')
  await expect(page.locator(`[data-study-session="${planId}"]`)).toContainText('完成算法习题')
  await expect(page.locator('#study-session-conflict')).toBeEmpty()
  expect(pageErrors).toEqual([])
})

test('自习日历导出显示浏览器时区并校验日期范围', async ({ page }) => {
  const downloads: string[] = []
  page.on('download', (download) => downloads.push(download.suggestedFilename()))

  await page.goto('/')
  await page.locator('#student').fill('demo-001')
  await page.locator('[data-tab="planner"]').click()

  const timeZone = await page.evaluate(() => Intl.DateTimeFormat().resolvedOptions().timeZone)
  const timeZoneNotice = page.locator('#study-gap-calendar-timezone')
  await expect(timeZoneNotice).toBeVisible()
  await expect(timeZoneNotice).toContainText(`浏览器时区 ${timeZone}`)

  const start = page.getByLabel('导出开始日期')
  const end = page.getByLabel('导出结束日期')
  const download = page.getByRole('button', { name: '导出自习计划日历 (.ics)' })
  const status = page.locator('#study-gap-calendar-status')

  await end.fill('2026-12-14')
  await start.fill('')
  await download.click()
  await expect(status).toContainText('请选择有效的开始和结束日期')

  await start.fill('2026-12-15')
  await download.click()
  await expect(status).toContainText('结束日期不能早于开始日期')
  expect(downloads).toEqual([])
})
