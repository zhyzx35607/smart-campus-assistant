import { expect, test } from '@playwright/test'

test('instructor publishes a course slot that a student books and cancels', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await page.goto('/?route=office-hours')

  await page.getByRole('button', { name: '教师管理' }).click()
  await page.locator('[name="course_code"]').fill('CS210')
  await page.locator('[name="course_title"]').fill('数据结构')
  await page.locator('[name="date"]').fill(new Date(Date.now() + 86_400_000).toISOString().slice(0, 10))
  await page.locator('[name="location"]').fill('理科楼 302')
  await page.getByRole('button', { name: '发布答疑时段' }).click()
  await expect(page.locator('#office-instructor-slots')).toContainText('数据结构')
  await expect(page.locator('#office-instructor-slots')).toContainText('可预约')

  await page.getByRole('button', { name: '学生预约' }).click()
  await page.locator('#student').fill('demo-002')
  await page.locator('#student').dispatchEvent('change')
  await page.locator('#office-slot-search [name="course_code"]').fill('CS210')
  await page.getByRole('button', { name: '查找可预约时段' }).click()
  const slot = page.locator('#office-slots .office-card')
  await expect(slot).toContainText('数据结构')
  await expect(slot).toContainText('周老师')
  await slot.getByRole('button', { name: '预约此时段' }).click()
  await expect(page.locator('#office-student-status')).toContainText('已预约')
  await expect(page.locator('#office-student-appointments')).toContainText('数据结构')
  await page.locator('#office-student-appointments').getByRole('button', { name: '取消预约' }).click()
  await expect(page.locator('#office-student-status')).toContainText('已取消')
  await expect(page.locator('#office-student-appointments')).toContainText('暂无即将到来的教师预约')
  await expect(pageErrors).toEqual([])
})
