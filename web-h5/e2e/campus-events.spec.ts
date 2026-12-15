import { readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

async function exportCalendar(page: Page, includedEventId: number, omittedEventIds: number[]) {
  const responsePromise = page.waitForResponse((response) =>
    response.url().includes('/api/campus-events/favorites/export')
      && response.request().method() === 'GET',
  )
  const downloadPromise = page.waitForEvent('download')
  await page.locator('#campus-events-export').click()

  const [response, download] = await Promise.all([responsePromise, downloadPromise])
  expect(response.status()).toBe(200)
  expect(response.headers()['content-type']).toContain('text/calendar')
  expect(download.suggestedFilename()).toBe('campus-event-favorites.ics')

  const exportedCount = Number(response.headers()['x-exported-count'])
  const downloadedPath = join(
    process.env.TMPDIR ?? tmpdir(),
    `campus-favorites-calendar-${process.pid}-${includedEventId}.ics`,
  )
  await download.saveAs(downloadedPath)
  const calendar = await readFile(downloadedPath, 'utf8')
  const exportedEvents = [...calendar.matchAll(/BEGIN:VEVENT\r?\n([\s\S]*?)\r?\nEND:VEVENT/g)]
    .map((match) => match[1])

  expect(calendar).toContain('BEGIN:VCALENDAR')
  expect(exportedCount).toBe(exportedEvents.length)
  expect(exportedCount).toBe(1)
  expect(exportedEvents).toHaveLength(1)
  expect(exportedEvents[0]).toContain(`UID:campus-event-${includedEventId}@nebula-campus`)
  for (const eventId of omittedEventIds) {
    expect(calendar).not.toContain(`UID:campus-event-${eventId}@nebula-campus`)
  }
  await expect(page.locator('#campus-events-export-feedback'))
    .toContainText(`实际包含 ${exportedCount} 场活动`)
}

test('学生可以选择收藏活动导出日历，取消收藏后重新导出会省略该活动', async ({ page, request }) => {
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
  expect(events.length).toBeGreaterThan(1)
  const firstEvent = events[0]
  const secondEvent = events[1]

  await page.goto(`/?route=campus-events#student_id=${student}`)
  const form = page.locator('#campus-events-filter')
  const eventList = page.locator('#campus-events-list')
  const favoritesList = page.locator('#campus-events-favorites-list')
  await form.locator('[name="from_date"]').fill(firstEvent.date)
  await form.locator('[name="to_date"]').fill(firstEvent.date)
  await form.getByRole('button', { name: '筛选活动' }).click()
  await expect(eventList.locator('.campus-event-card')).toHaveCount(1)

  const firstCard = eventList.locator('.campus-event-card').filter({ hasText: firstEvent.title })
  await expect(firstCard).toContainText(firstEvent.title)
  await expect(firstCard).toContainText(firstEvent.start_time)
  await expect(firstCard).toContainText(firstEvent.end_time)
  await expect(firstCard).toContainText(firstEvent.location)
  await firstCard.getByRole('button', { name: `收藏：${firstEvent.title}` }).click()
  await expect(favoritesList.locator('.campus-event-card').filter({ hasText: firstEvent.title }))
    .toHaveCount(1)

  await form.locator('[name="from_date"]').fill(secondEvent.date)
  await form.locator('[name="to_date"]').fill(secondEvent.date)
  await form.getByRole('button', { name: '筛选活动' }).click()
  const secondCard = eventList.locator('.campus-event-card').filter({ hasText: secondEvent.title })
  await expect(eventList.locator('.campus-event-card')).toHaveCount(1)
  await secondCard.getByRole('button', { name: `收藏：${secondEvent.title}` }).click()
  await expect(favoritesList.locator('.campus-event-card')).toHaveCount(2)

  const firstSelection = favoritesList.locator(`[data-campus-event-select="${firstEvent.id}"]`)
  await firstSelection.check()
  await expect(page.locator('#campus-events-selection-count')).toHaveText('已选择 1 场活动')
  await expect(page.locator('#campus-events-export')).toBeEnabled()

  const screenshotPath = join(
    process.env.TMPDIR ?? tmpdir(),
    `campus-favorites-calendar-${process.pid}.png`,
  )
  await page.screenshot({ path: screenshotPath, fullPage: true })
  console.log(`Screenshot saved: ${screenshotPath}`)

  await exportCalendar(page, firstEvent.id, [secondEvent.id])

  const firstFavorite = favoritesList.locator('.campus-event-card').filter({ hasText: firstEvent.title })
  await firstFavorite.getByRole('button', { name: `取消收藏：${firstEvent.title}` }).click()
  await expect(firstFavorite).toHaveCount(0)
  await expect(page.locator('#campus-events-selection-count')).toHaveText('已选择 0 场活动')

  await page.reload()
  await expect(favoritesList.locator('.campus-event-card')).toHaveCount(1)
  await expect(favoritesList).toContainText(secondEvent.title)
  await expect(favoritesList).not.toContainText(firstEvent.title)
  await favoritesList.locator(`[data-campus-event-select="${secondEvent.id}"]`).check()
  await exportCalendar(page, secondEvent.id, [firstEvent.id])

  const finalState = await request.get(`${apiBase}/api/campus-events`, {
    params: { student_id: student },
  })
  expect(finalState.ok()).toBe(true)
  const finalItems = (await finalState.json()).items
  expect(finalItems.find((item: { id: number }) => item.id === firstEvent.id).is_favorite).toBe(false)
  expect(finalItems.find((item: { id: number }) => item.id === secondEvent.id).is_favorite).toBe(true)
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(failedResponses).toEqual([])
})
