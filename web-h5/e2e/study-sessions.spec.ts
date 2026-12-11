import { expect, test } from '@playwright/test'

const phase = process.env.STUDY_SESSIONS_PHASE
const student = 'demo-001'
const taskTitle = '复习考试重点-期末冒烟'

async function openStudySessions(page: import('@playwright/test').Page) {
  await page.goto('/?route=study-sessions#student_id=demo-001')
  await expect(page.locator('#student')).toHaveValue(student)
  await expect(page.locator('#study-sessions')).toBeVisible()
  await expect(page.getByTestId('study-session-source')).toContainText('数据素养期末考')
}

test('从已有课表考试创建复习阶段、按日期浏览并勾选完成', async ({ page }) => {
  test.skip(phase !== 'create', '仅在创建阶段运行。')
  test.setTimeout(60_000)
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await openStudySessions(page)
  const source = page.getByTestId('study-session-source')
  const examOption = source.locator('option').filter({ hasText: '数据素养期末考' }).first()
  const sourceId = await examOption.getAttribute('value')
  expect(sourceId).toContain('scheduled_exam|')
  await source.selectOption(sourceId!)

  const stageOne = page.locator('[data-stage-title="0"]')
  await stageOne.fill(taskTitle)
  const firstDate = await page.locator('[data-stage-date="0"]').inputValue()
  const secondDate = await page.locator('[data-stage-date="1"]').inputValue()
  await page.getByTestId('study-session-create').click()

  const created = page.locator('[data-study-session-task-list]')
  await expect(created).toContainText(taskTitle)
  await expect(page.getByTestId('study-session-date')).toHaveValue(firstDate)
  const taskCheckbox = created.locator('input[data-testid^="study-session-task-complete-"]').first()
  const taskId = await taskCheckbox.getAttribute('data-session-complete')
  expect(taskId).toBeTruthy()

  await page.getByTestId('study-session-date').fill(secondDate)
  await expect(created).toContainText('完成练习')
  await page.getByTestId('study-session-date').fill(firstDate)
  await expect(created).toContainText(taskTitle)

  const saved = page.waitForResponse((response) =>
    response.request().method() === 'PATCH'
      && response.url().includes(`/api/study-sessions/tasks/${taskId}`),
  )
  await taskCheckbox.check()
  expect((await saved).ok()).toBe(true)
  await expect(created.getByTestId(`study-session-task-complete-${taskId}`)).toBeChecked()

  await page.locator('nav [data-tab="chat"]').click()
  const homeTask = page.locator(`#today-study-sessions [data-testid="study-session-home-task-${taskId}"]`)
  await expect(homeTask).toContainText(taskTitle)
  await expect(homeTask.getByTestId(`study-session-home-task-complete-${taskId}`)).toBeChecked()
  expect(pageErrors).toEqual([])
})

test('API 重启后首页仍显示已完成的考试复习任务', async ({ page }) => {
  test.skip(phase !== 'restart', '仅在 API 重启后运行。')
  test.setTimeout(60_000)
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  await page.goto('/#student_id=demo-001')
  await expect(page.locator('#student')).toHaveValue(student)
  await expect(page.locator('#chat')).toBeVisible()

  const home = page.locator('#today-study-sessions')
  await expect(home).toContainText(taskTitle)
  const homeTask = home.locator('[data-testid^="study-session-home-task-"]').filter({ hasText: taskTitle })
  const homeCheckbox = homeTask.locator('input[data-testid^="study-session-home-task-complete-"]')
  await expect(homeCheckbox).toBeChecked()
  const taskId = await homeCheckbox.getAttribute('data-session-complete')
  expect(taskId).toBeTruthy()

  await page.locator('nav [data-tab="study-sessions"]').click()
  await expect(page.locator('[data-study-session-task-list]')).toContainText(taskTitle)
  await expect(page.getByTestId(`study-session-task-complete-${taskId}`)).toBeChecked()
  expect(pageErrors).toEqual([])
})
