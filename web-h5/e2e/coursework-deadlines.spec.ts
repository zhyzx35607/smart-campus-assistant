import { expect, test } from '@playwright/test'

async function localDateTime(
  page: import('@playwright/test').Page,
  daysFromToday: number,
  hour = 23,
  minute = 59,
): Promise<string> {
  return page.evaluate(({ daysFromToday, hour, minute }) => {
    const date = new Date()
    date.setDate(date.getDate() + daysFromToday)
    date.setHours(hour, minute, 0, 0)
    const pad = (value: number) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
  }, { daysFromToday, hour, minute })
}

async function addCoursework(
  page: import('@playwright/test').Page,
  fields: { course: string; title: string; dueAt: string; notes?: string; submitUrl?: string },
) {
  const form = page.locator('#coursework-form')
  await form.locator('[name="course"]').selectOption({ label: fields.course })
  await form.locator('[name="title"]').fill(fields.title)
  await form.locator('[name="due_at"]').fill(fields.dueAt)
  await form.locator('[name="notes"]').fill(fields.notes ?? '')
  await form.locator('[name="submit_url"]').fill(fields.submitUrl ?? '')
  await expect(form.locator('#coursework-save')).toHaveText('添加作业')
  await form.locator('#coursework-save').click()
  await expect(page.locator('#coursework-groups')).toContainText(fields.title)
}

function courseworkCard(root: import('@playwright/test').Locator, title: string) {
  return root.locator('[data-coursework]').filter({ hasText: title })
}

test('学生在首页按课程查看、完成和重新打开作业', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/')
  const localHour = await page.evaluate(() => new Date().getHours())
  expect(localHour).toBeGreaterThanOrEqual(10)
  expect(localHour).toBeLessThan(15)
  const home = page.locator('#home-coursework')
  await expect(home).toContainText('课程作业')
  await expect(home).toContainText('勾选只记录本人完成，不代表已在学校系统提交')
  await home.locator('[data-open-coursework]').click()
  await expect(page.locator('#coursework')).toBeVisible()
  await expect(page.locator('#coursework-course-select')).toContainText('数据素养')
  await expect(page.locator('#coursework-course-select')).toContainText('星图设计')
  const submitUrl = new URL('/?route=coursework', page.url()).href

  await addCoursework(page, {
    course: '数据素养', title: '数据素养-今天', dueAt: await localDateTime(page, 0), notes: '完成实验报告',
  })
  await addCoursework(page, {
    course: '星图设计', title: '星图设计-今天', dueAt: await localDateTime(page, 0, 23, 58),
  })
  await addCoursework(page, {
    course: '数据素养', title: '数据素养-五天后', dueAt: await localDateTime(page, 5),
    notes: '阅读数据并上传实验报告', submitUrl,
  })
  await addCoursework(page, {
    course: '数据素养', title: '数据素养-明日零点', dueAt: await localDateTime(page, 1, 0, 15),
  })
  await addCoursework(page, {
    course: '星图设计', title: '星图设计-四天后', dueAt: await localDateTime(page, 4),
  })
  await addCoursework(page, {
    course: '星图设计', title: '星图设计-七天后', dueAt: await localDateTime(page, 7),
  })
  await addCoursework(page, {
    course: '数据素养', title: '数据素养-八天后', dueAt: await localDateTime(page, 8),
  })
  await addCoursework(page, {
    course: '数据素养', title: '数据素养-逾期', dueAt: await localDateTime(page, -1),
  })
  await addCoursework(page, {
    course: '星图设计', title: '星图设计-逾期', dueAt: await localDateTime(page, -1, 21, 0),
  })

  await page.locator('nav [data-tab="chat"]').click()
  const upcomingHomeTask = courseworkCard(home.locator('[data-coursework-group="upcoming"]'), '数据素养-五天后')
  await expect(upcomingHomeTask).toBeVisible()
  const homeDeadline = await upcomingHomeTask.locator('.coursework-deadline').innerText()
  const homeDetailToggle = upcomingHomeTask.locator('[data-coursework-home-detail]')
  await expect(homeDetailToggle).toHaveText('查看作业详情')
  await homeDetailToggle.click()
  const homeDetails = upcomingHomeTask.locator('[data-coursework-home-details]')
  await expect(homeDetails).toBeVisible()
  await expect(homeDetails).toContainText('阅读数据并上传实验报告')
  await expect(homeDetails.locator('[data-coursework-link]')).toHaveAttribute('href', submitUrl)
  await page.locator('nav [data-tab="class-calendar"]').click()
  const calendarTask = page.locator('#ct-personal-coursework [data-calendar-coursework]').filter({ hasText: '数据素养-五天后' })
  await expect(calendarTask).toBeVisible()
  await expect(calendarTask.locator('[data-coursework-deadline]')).toHaveText(homeDeadline)
  await calendarTask.locator('[data-coursework-detail]').click()
  const courseworkDetails = calendarTask.locator('[data-coursework-details]')
  await expect(courseworkDetails).toBeVisible()
  await expect(calendarTask.locator('summary')).toContainText('数据素养-五天后')
  await expect(courseworkDetails).toContainText('阅读数据并上传实验报告')
  await expect(courseworkDetails.locator('[data-coursework-link]')).toHaveAttribute('href', submitUrl)
  await expect(courseworkDetails.locator('[data-coursework-link]')).toHaveAttribute('target', '_blank')
  await page.locator('nav [data-tab="chat"]').click()
  await home.locator('[data-open-coursework]').click()
  await expect(page.locator('#coursework')).toBeVisible()

  const manager = page.locator('#coursework-groups')
  const group = (name: string) => manager.locator(`[data-coursework-group="${name}"]`)
  await expect(group('today').locator('[data-coursework]')).toHaveCount(2)
  await expect(group('upcoming').locator('[data-coursework]')).toHaveCount(4)
  await expect(group('later').locator('[data-coursework]')).toHaveCount(1)
  await expect(group('overdue').locator('[data-coursework]')).toHaveCount(2)
  await expect(group('today').locator('[data-coursework]').first()).toHaveAttribute('data-coursework-title', '星图设计-今天')
  await expect(group('today').locator('[data-coursework]').nth(1)).toHaveAttribute('data-coursework-title', '数据素养-今天')
  await expect(group('overdue').locator('[data-coursework]').first()).toHaveAttribute('data-coursework-title', '星图设计-逾期')
  await expect(group('overdue').locator('[data-coursework]').nth(1)).toHaveAttribute('data-coursework-title', '数据素养-逾期')
  await expect(group('upcoming').locator('[data-coursework]').first()).toHaveAttribute('data-coursework-title', '数据素养-明日零点')
  await expect(group('upcoming').locator('[data-coursework]').nth(1)).toHaveAttribute('data-coursework-title', '星图设计-四天后')
  await expect(group('upcoming').locator('[data-coursework]').nth(2)).toHaveAttribute('data-coursework-title', '数据素养-五天后')
  await expect(group('upcoming').locator('[data-coursework]').nth(3)).toHaveAttribute('data-coursework-title', '星图设计-七天后')

  await page.locator('#coursework-course-filter').selectOption({ label: '星图设计' })
  await expect(group('today').locator('[data-coursework]')).toHaveCount(1)
  await expect(group('upcoming').locator('[data-coursework]')).toHaveCount(2)
  await expect(group('overdue').locator('[data-coursework]')).toHaveCount(1)
  await page.locator('#coursework-course-filter').selectOption('')

  const weekViewButton = page.locator('[data-coursework-view="week"]')
  await weekViewButton.click()
  await expect(weekViewButton).toHaveAttribute('aria-pressed', 'true')
  const weekDays = page.locator('#coursework-week-days [data-coursework-day]')
  const expectedWeekDays = await page.evaluate(() => {
    const monday = new Date()
    monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7))
    return Array.from({ length: 7 }, (_, index) => {
      const date = new Date(monday)
      date.setDate(monday.getDate() + index)
      const pad = (value: number) => String(value).padStart(2, '0')
      return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
    })
  })
  await expect(weekDays).toHaveCount(7)
  await expect(weekDays.evaluateAll((days) => days.map((day) => day.getAttribute('data-coursework-day')))).resolves.toEqual(expectedWeekDays)
  const todayKey = await page.evaluate(() => {
    const date = new Date()
    const pad = (value: number) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
  })
  const todayWeekDay = page.locator(`#coursework-week-days [data-coursework-day="${todayKey}"]`)
  await expect(todayWeekDay.locator('[data-coursework]')).toHaveCount(2)
  await expect(todayWeekDay.locator('[data-coursework]').first()).toHaveAttribute('data-coursework-title', '星图设计-今天')
  const currentWeekRange = await page.locator('#coursework-week-range').innerText()
  const currentWeekButton = page.locator('[data-coursework-week-current]')
  await expect(currentWeekButton).toBeDisabled()
  await page.getByRole('button', { name: '上一周' }).click()
  await expect(page.locator('#coursework-week-range')).not.toHaveText(currentWeekRange)
  await expect(currentWeekButton).toBeEnabled()
  await page.getByRole('button', { name: '下一周' }).click()
  await expect(page.locator('#coursework-week-range')).toHaveText(currentWeekRange)
  await expect(currentWeekButton).toBeDisabled()
  await weekViewButton.click()
  await expect(page.locator('#coursework-list-view')).toBeVisible()
  await expect(page.locator('[data-coursework-view="groups"]')).toHaveAttribute('aria-pressed', 'true')

  const submission = courseworkCard(group('upcoming'), '数据素养-五天后').locator('[data-coursework-link]')
  await expect(submission).toHaveAttribute('href', submitUrl)
  const popupPromise = page.waitForEvent('popup')
  await submission.click()
  const popup = await popupPromise
  await expect(popup).toHaveURL(submitUrl)
  await popup.close()

  await courseworkCard(group('upcoming'), '数据素养-五天后').locator('[data-coursework-edit]').click()
  await page.locator('#coursework-form [name="title"]').fill('数据素养-修订后')
  await page.locator('#coursework-form [name="notes"]').fill('更新后的提交要求')
  await page.getByRole('button', { name: '保存修改' }).click()
  await expect(manager).toContainText('数据素养-修订后')
  await expect(courseworkCard(group('upcoming'), '数据素养-修订后')).toContainText('更新后的提交要求')

  await courseworkCard(group('overdue'), '星图设计-逾期').locator('[data-coursework-delete]').click()
  await expect(group('overdue').locator('[data-coursework]')).toHaveCount(1)

  await page.locator('nav [data-tab="chat"]').click()
  const homeToday = home.locator('[data-coursework-group="today"]')
  await expect(homeToday).toContainText('数据素养-今天')
  await expect(homeToday.locator('[data-coursework]')).toHaveCount(2)
  await homeToday.getByRole('checkbox', { name: '标记完成：数据素养-今天' }).check()
  await expect(homeToday).not.toContainText('数据素养-今天')
  const homeCompleted = home.locator('[data-coursework-group="completed"]')
  const homeCompletedCard = courseworkCard(homeCompleted, '数据素养-今天')
  await expect(homeCompletedCard).toBeVisible()
  await expect(homeCompletedCard.locator('[data-coursework-complete]')).toBeChecked()

  await page.reload()
  await page.locator('nav [data-tab="chat"]').click()
  const completedAfterReload = courseworkCard(home.locator('[data-coursework-group="completed"]'), '数据素养-今天')
  await expect(completedAfterReload).toBeVisible()
  await expect(completedAfterReload.locator('[data-coursework-complete]')).toBeChecked()
  await completedAfterReload.locator('[data-coursework-complete]').uncheck()
  await expect(home.locator('[data-coursework-group="today"]')).toContainText('数据素养-今天')
  await expect(home.locator('[data-coursework-group="completed"]')).not.toContainText('数据素养-今天')

  await page.reload()
  await page.locator('nav [data-tab="chat"]').click()
  await expect(home.locator('[data-coursework-group="today"] [data-coursework-title="数据素养-今天"]')).toBeVisible()
  await expect(home.locator('[data-coursework-group="completed"]')).not.toContainText('数据素养-今天')
  await expect(home.locator('[data-coursework-group="today"] [data-coursework]')).toHaveCount(2)
  await expect(home.locator('[data-coursework-group="upcoming"] [data-coursework]')).toHaveCount(4)
  await expect(home.locator('[data-coursework-group="overdue"] [data-coursework]')).toHaveCount(1)
  await home.locator('#home-course-filter').selectOption({ label: '星图设计' })
  await expect(home.locator('[data-coursework-group="today"] [data-coursework]')).toHaveCount(1)
  await expect(home.locator('[data-coursework-group="upcoming"] [data-coursework]')).toHaveCount(2)
  await expect(home.locator('[data-coursework-group="overdue"] [data-coursework]')).toHaveCount(0)
  await home.locator('#home-course-filter').selectOption('')
  await expect(home.locator('[data-coursework-group="overdue"] [data-coursework]')).toHaveCount(1)
  await page.reload()
  await page.locator('nav [data-tab="chat"]').click()
  await expect(home.locator('[data-coursework-group="today"]')).toContainText('数据素养-今天')
  expect(pageErrors).toEqual([])
})
