import { expect, test } from '@playwright/test'

test('学生可查询空闲教室并看到课程冲突提示', async ({ page }) => {
  const browserErrors: string[] = []
  const serverErrors: string[] = []
  page.on('console', (message) => {
    if (message.type() === 'error') browserErrors.push(message.text())
  })
  page.on('pageerror', (error) => browserErrors.push(error.message))
  page.on('response', (response) => {
    if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`)
  })

  await page.goto('/#student_id=demo-001')

  const entry = page.getByRole('button', { name: '空闲教室' })
  await expect(entry).toBeVisible()
  await entry.click()

  const form = page.locator('#classroom-form')
  await expect(form).toBeVisible()
  await form.locator('[name="date"]').fill('2026-12-14')
  await form.locator('[name="start"]').fill('10:30')
  await form.locator('[name="end"]').fill('12:00')
  await form.locator('[name="campus"]').selectOption('晨光校区')
  await form.locator('[name="room_type"]').selectOption('阶梯教室')
  await form.locator('[name="building"]').selectOption('晨光教学楼')
  await form.getByRole('button', { name: '查询教室' }).click()

  const results = page.locator('#classroom-results')
  const availableRoom = results.locator('article.result')
  await expect(availableRoom).toHaveCount(1)
  await expect(availableRoom).toContainText('302')
  await expect(availableRoom).toContainText('晨光校区 · 晨光教学楼 302')
  await expect(availableRoom).toContainText('容量：36 人')
  await expect(availableRoom).toContainText('2026-12-14')
  await expect(availableRoom).toContainText('可用 10:30–12:00')

  await form.locator('[name="start"]').fill('09:30')
  await form.locator('[name="end"]').fill('10:00')
  await form.getByRole('button', { name: '查询教室' }).click()

  await expect(results).toContainText('2026-12-14 09:30–10:00 与本人课程冲突：数据素养，请换一个时段。')
  await expect(results.locator('article.result')).toHaveCount(0)

  await page.locator('#student').fill('missing-timetable')
  await form.getByRole('button', { name: '查询教室' }).click()
  await expect(results).toContainText('当前无法读取你的个人课表')
  await expect(results).toContainText('暂不显示教室')

  await page.locator('#student').fill('demo-001')
  await form.locator('[name="start"]').fill('10:30')
  await form.locator('[name="end"]').fill('12:00')
  await form.locator('[name="campus"]').selectOption('星轨校区')
  await form.locator('[name="building"]').selectOption('晨光教学楼')
  await form.getByRole('button', { name: '查询教室' }).click()
  await expect(results).toContainText('没有符合所选筛选条件的空闲教室')
  await expect(results.locator('article.result')).toHaveCount(0)
  expect(browserErrors).toEqual([])
  expect(serverErrors).toEqual([])
})
