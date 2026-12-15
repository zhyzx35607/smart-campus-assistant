import { expect, test } from '@playwright/test'

test('学生按日期查看校园活动并收藏、取消收藏', async ({ page, request }) => {
  const student = `campus-events-${Date.now()}`
  const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
  const apiBase = `http://127.0.0.1:${apiPort}`
  const pageErrors: string[] = []
  const consoleErrors: string[] = []
  const failedResponses: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') {
      consoleErrors.push(`${message.text()} (${message.location().url})`)
    }
  })
  page.on('response', (response) => {
    if (response.status() >= 400) failedResponses.push(`${response.status()} ${response.url()}`)
  })

  const response = await request.get(`${apiBase}/api/campus-events`, {
    params: { student_id: student },
  })
  expect(response.ok()).toBe(true)
  const events = (await response.json()).items
  expect(events.length).toBeGreaterThan(0)
  const event = events[0]

  await page.goto(`/?route=campus-events#student_id=${student}`)
  const form = page.locator('#campus-events-filter')
  await form.locator('[name="from_date"]').fill(event.date)
  await form.locator('[name="to_date"]').fill(event.date)
  const filteredEvents = page.locator('.campus-event-card')
  await form.getByRole('button', { name: '筛选活动' }).click()
  await expect(filteredEvents).toHaveCount(1)

  const card = filteredEvents.first()
  await expect(card).toContainText(event.title)
  await expect(card).toContainText(event.start_time)
  await expect(card).toContainText(event.end_time)
  await expect(card).toContainText(event.location)
  const favorite = card.getByRole('button', { name: `收藏：${event.title}` })
  await favorite.click()
  await expect(card.getByRole('button', { name: `取消收藏：${event.title}` })).toHaveAttribute('aria-pressed', 'true')

  await page.reload()
  await form.locator('[name="from_date"]').fill(event.date)
  await form.locator('[name="to_date"]').fill(event.date)
  await form.getByRole('button', { name: '筛选活动' }).click()
  const persistedCard = page.locator('.campus-event-card').filter({ hasText: event.title })
  const unfavorite = persistedCard.getByRole('button', { name: `取消收藏：${event.title}` })
  await expect(unfavorite).toHaveAttribute('aria-pressed', 'true')
  await unfavorite.click()
  await expect(persistedCard.getByRole('button', { name: `收藏：${event.title}` }))
    .toHaveAttribute('aria-pressed', 'false')

  const finalState = await request.get(`${apiBase}/api/campus-events`, {
    params: { student_id: student, from_date: event.date, to_date: event.date },
  })
  expect(finalState.ok()).toBe(true)
  expect((await finalState.json()).items[0].is_favorite).toBe(false)
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(failedResponses).toEqual([])
})
