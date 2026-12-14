import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

test('学生按日期预览并下载全部日程、仅课程或仅作业', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
  page.on('response', (response) => {
    if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`)
  })

  await page.addInitScript(() => {
    localStorage.setItem('nebula-coursework-v1:demo-001', JSON.stringify({
      assignments: [
        { id: 'smoke-date-only', title: '指定日期阅读', course: '数据素养', kind: 'assignment', deadline: '2026-11-02' },
        { id: 'smoke-undated', title: '待安排草稿', course: '数据素养', kind: 'assignment' },
      ],
    }))
  })

  const student = 'demo-001'
  const start = '2026-10-05'
  const end = '2026-11-02'
  const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
  const courseworkUrl = `http://127.0.0.1:${apiPort}/api/coursework`
  const assignment = await request.post(courseworkUrl, {
    data: { student_id: student, title: '限时课程报告', course: '数据素养', due_at: '2026-10-04T16:15:00Z' },
  })
  expect(assignment.status()).toBe(201)
  const { item } = await assignment.json() as { item: { id: number } }

  try {
    await page.goto(`/?route=class-timetable#student_id=${student}`)
    await page.locator('#ct-reminder').selectOption('30')
    await page.locator('#ct-combined-export summary').click()
    await page.locator('#ct-export-start').fill(start)
    await page.locator('#ct-export-end').fill(end)

    const previewPanel = page.locator('#ct-export-preview')
    const skippedItems = previewPanel.locator('#ct-export-skipped > li')
    const waitForExport = (format: 'preview' | 'ics') => page.waitForResponse((response) => {
      const exportRequest = response.request()
      return new URL(response.url()).pathname === '/api/calendar/export'
        && exportRequest.method() === 'POST'
        && exportRequest.postDataJSON()?.format === format
    })

    for (const [kind, courseCount, courseworkCount] of [
      ['all', 10, 2], ['courses', 10, 0], ['coursework', 0, 2],
    ] as const) {
      await test.step(kind, async () => {
        await page.locator('#ct-export-kind').selectOption(kind)
        const [response] = await Promise.all([waitForExport('preview'), page.locator('#ct-preview').click()])
        expect(response.ok()).toBeTruthy()
        const selection = response.request().postDataJSON()
        expect(selection).toMatchObject({
          student_id: student, kind, export_start: start, export_end: end, reminder_minutes: 30,
        })

        const allDayCount = courseworkCount ? 1 : 0
        const skippedCount = courseworkCount ? 1 : 0
        const total = courseCount + courseworkCount
        expect(await response.json()).toMatchObject({
          total,
          course_count: courseCount,
          coursework_count: courseworkCount,
          all_day_count: allDayCount,
          skipped_count: skippedCount,
          time_zone: 'Asia/Shanghai',
          export_start: start,
          export_end: end,
        })
        for (const [name, count] of Object.entries({
          total, course: courseCount, coursework: courseworkCount, 'all-day': allDayCount, skipped: skippedCount,
        })) {
          await expect(previewPanel.locator(`[data-calendar-count="${name}"]`)).toHaveText(String(count))
        }
        await expect(previewPanel.locator('#ct-export-time-zone')).toHaveText('Asia/Shanghai')
        await expect(skippedItems).toHaveCount(skippedCount)
        if (skippedCount) {
          await expect(skippedItems.first()).toContainText('待安排草稿')
          await expect(skippedItems.first()).toContainText('截止')
        }

        const [download, downloadResponse] = await Promise.all([
          page.waitForEvent('download'), waitForExport('ics'), page.locator('#ct-calendar-download').click(),
        ])
        expect(downloadResponse.ok()).toBeTruthy()
        expect(downloadResponse.headers()['content-type']).toMatch(/^text\/calendar(?:;|$)/i)
        expect(downloadResponse.request().postDataJSON()).toEqual({ ...selection, format: 'ics' })
        expect(download.suggestedFilename()).toBe('campus-calendar.ics')
        const downloadPath = await download.path()
        if (!downloadPath) throw new Error('无法读取下载的日历文件。')
        expect(await readFile(downloadPath)).toEqual(await downloadResponse.body())
      })
    }
    expect(errors).toEqual([])
  } finally {
    const deletion = await request.delete(`${courseworkUrl}/${item.id}`, { params: { student_id: student } })
    expect(deletion.ok()).toBeTruthy()
  }
})
