import { expect, test, type Page } from '@playwright/test'

const expectSmoke = expect.configure({ timeout: 15_000 })

type RoomSearchResult = {
  items: Array<{ id: string; capacity: number }>
  conflicts: Array<{ title: string }>
}

async function searchRooms(page: Page, expectedParams: Record<string, string>): Promise<RoomSearchResult> {
  const responsePromise = page.waitForResponse((response) =>
    response.request().method() === 'GET' && new URL(response.url()).pathname === '/api/room-finder',
  )
  await page.locator('#classroom-form').getByRole('button', { name: '查询教室' }).click()
  const response = await responsePromise
  expect(response.status()).toBe(200)
  const requestUrl = new URL(response.url())
  expect(requestUrl.origin).toBe(`http://127.0.0.1:${process.env.CAMPUS_API_PORT ?? '8000'}`)
  for (const [name, value] of Object.entries(expectedParams)) {
    expect(requestUrl.searchParams.get(name), name).toBe(value)
  }
  return await response.json() as RoomSearchResult
}

test('真实空教室查询排除占用课程，显示容量和可用时段并提示无结果与本人冲突', async ({ page }) => {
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

  await page.goto('/#student_id=demo-001')
  await expectSmoke(page.locator('#student')).toHaveValue('demo-001')
  await page.locator('nav [data-tab="classrooms"]').click()
  await expectSmoke(page.locator('#classrooms')).toBeVisible()
  await expectSmoke(page.getByRole('heading', { name: '空闲教室', exact: true })).toBeVisible()

  const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
  const occupiedSchedule = await page.request.post(`http://127.0.0.1:${apiPort}/api/tools/query_course_schedule`, {
    data: { student_id: 'demo-002', kind: 'course' },
  })
  expect(occupiedSchedule.status()).toBe(200)
  expect((await occupiedSchedule.json()).items).toEqual(expect.arrayContaining([
    expect.objectContaining({
      title: '校园生态', weekday: 2, start: '13:30', end: '15:00', building: '晨光教学楼', classroom: '201',
    }),
  ]))

  const form = page.locator('#classroom-form')
  const results = page.locator('#classroom-results')
  const query = { student_id: 'demo-001', date: '2026-11-03', start: '13:30', end: '14:30', min_capacity: '36' }
  await expectSmoke(form.getByLabel('最低容量（人）', { exact: true })).toHaveAttribute('min', '1')
  await expectSmoke(form.getByLabel('最低容量（人）', { exact: true })).toHaveAttribute('max', '1000')
  await form.getByLabel('日期', { exact: true }).fill(query.date)
  await form.getByLabel('开始时间', { exact: true }).fill(query.start)
  await form.getByLabel('结束时间', { exact: true }).fill(query.end)
  await form.getByLabel('最低容量（人）', { exact: true }).fill(query.min_capacity)
  const available = await searchRooms(page, query)
  expect(available.conflicts).toEqual([])
  expect(available.items.map((room) => room.id).sort()).toEqual(['light-302', 'orbit-204'])
  expect(available.items.every((room) => room.capacity >= 36)).toBe(true)
  await expectSmoke(results.locator('article.result')).toHaveCount(2)
  for (const room of [
    { name: '302', capacity: 36, location: '晨光教学楼 302' },
    { name: '204', capacity: 48, location: '星轨教学楼 204' },
  ]) {
    const card = results.locator('article.result').filter({
      has: page.locator('strong').getByText(room.name, { exact: true }),
    })
    await expectSmoke(card).toBeVisible()
    await expectSmoke(card).toContainText(room.location)
    await expectSmoke(card).toContainText(`${room.capacity} 座`)
    await expectSmoke(card).toContainText(query.date)
    await expectSmoke(card).toContainText('可用 13:30–14:30')
  }
  await expectSmoke(results.locator('strong').getByText('201', { exact: true })).toHaveCount(0)
  await expectSmoke(results.locator('strong').getByText('101', { exact: true })).toHaveCount(0)

  await form.getByLabel('最低容量（人）', { exact: true }).fill('48')
  await form.locator('select[name="campus"]').selectOption('星轨校区')
  await form.locator('select[name="room_type"]').selectOption('阶梯教室')
  await form.locator('select[name="building"]').selectOption('星轨教学楼')
  const filters = { campus: '星轨校区', room_type: '阶梯教室', building: '星轨教学楼' }
  const filtered = await searchRooms(page, { ...query, ...filters, min_capacity: '48' })
  expect(filtered.items.map((room) => room.id)).toEqual(['orbit-204'])
  await expectSmoke(results.locator('article.result')).toHaveCount(1)
  await expectSmoke(results).toContainText('48 座')
  await expectSmoke(results.locator('strong')).toHaveText('204')

  await form.locator('select[name="campus"]').selectOption('')
  await form.locator('select[name="room_type"]').selectOption('')
  await form.locator('select[name="building"]').selectOption('')
  await form.getByLabel('最低容量（人）', { exact: true }).fill('61')
  const empty = await searchRooms(page, { ...query, min_capacity: '61' })
  expect(empty.items).toEqual([])
  expect(empty.conflicts).toEqual([])
  await expectSmoke(results).toHaveText('在 2026-11-03 13:30–14:30 没有符合筛选条件的空闲教室。')
  await expectSmoke(results.locator('article.result')).toHaveCount(0)

  await form.getByLabel('日期', { exact: true }).fill('2026-11-04')
  await form.getByLabel('开始时间', { exact: true }).fill('14:00')
  await form.getByLabel('结束时间', { exact: true }).fill('15:00')
  await form.getByLabel('最低容量（人）', { exact: true }).fill('36')
  const conflict = await searchRooms(page, { ...query, date: '2026-11-04', start: '14:00', end: '15:00' })
  expect(conflict.items).toEqual([])
  expect(conflict.conflicts).toEqual(expect.arrayContaining([expect.objectContaining({ title: '星图设计' })]))
  await expectSmoke(results).toHaveText('你在 2026-11-04 14:00–15:00 有课程冲突：星图设计，请换一个时段。')
  await expectSmoke(results.locator('article.result')).toHaveCount(0)

  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(serverErrors).toEqual([])
})
