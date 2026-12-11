import { expect, test } from '@playwright/test'

test('真实课表课程可创建、编辑、筛选和重新打开课堂笔记', async ({ page, request }) => {
  const pageErrors: string[] = []
  let noteId: number | string | undefined
  page.on('pageerror', (error) => pageErrors.push(error.message))

  try {
    const courseCalendar = page.waitForResponse((response) =>
      response.request().method() === 'GET'
      && new URL(response.url()).pathname === '/api/course-calendar',
    )
    await page.goto('/?route=class-timetable#student_id=demo-001')
    const courseNotesButton = page.locator('[data-course-notes-for="数据素养"]')
    await expect(courseNotesButton).toBeVisible()
    expect((await courseCalendar).ok()).toBe(true)
    await courseNotesButton.click()
    await expect(page.locator('#course-notes-course')).toHaveValue('数据素养')

    const title = `课堂笔记实跑-${Date.now()}`
    const noteForm = page.locator('#course-notes-form')
    await page.locator('#course-notes-create').click()
    await expect(noteForm).toBeVisible()
    await noteForm.locator('[name="title"]').fill(title)
    await noteForm.locator('[name="date"]').fill('2026-12-10')
    await noteForm.locator('[name="content"]').fill('初稿记录：数据清洗流程。')
    const createResponsePromise = page.waitForResponse((response) =>
      response.request().method() === 'POST'
      && new URL(response.url()).pathname === '/api/course-notes',
    )
    await noteForm.getByRole('button', { name: '保存笔记' }).click()
    const createResponse = await createResponsePromise
    expect(createResponse.status()).toBe(201)
    noteId = (await createResponse.json()).item.id

    await expect(page.locator('#course-notes-detail').getByRole('heading', { name: title })).toBeVisible()
    await expect(page.locator('#course-notes-detail .course-note-content')).toHaveText('初稿记录：数据清洗流程。')
    await expect(page.locator('#course-notes-detail')).toContainText('2026-12-10')
    await page.getByRole('button', { name: '编辑' }).click()
    await expect(noteForm.locator('[name="title"]')).toHaveValue(title)
    await noteForm.locator('[name="content"]').fill('修订记录：数据清洗、缺失值处理和字段校验。')
    await noteForm.getByRole('button', { name: '保存笔记' }).click()
    await expect(page.locator('#course-notes-detail .course-note-content'))
      .toHaveText('修订记录：数据清洗、缺失值处理和字段校验。')

    await page.getByRole('button', { name: '返回搜索结果' }).click()
    const otherCourseResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '星图设计'
    })
    await page.locator('#course-notes-course').selectOption({ label: '星图设计' })
    expect((await otherCourseResponse).ok()).toBe(true)
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(0)

    const courseFilterResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '数据素养'
    })
    await page.locator('#course-notes-course').selectOption({ label: '数据素养' })
    expect((await courseFilterResponse).ok()).toBe(true)
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(1)

    await page.locator('#course-notes-keyword').fill('缺失值处理')
    const keywordResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '数据素养'
        && url.searchParams.get('keyword') === '缺失值处理'
    })
    await page.getByRole('button', { name: '搜索' }).click()
    expect((await keywordResponse).ok()).toBe(true)
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(1)
    await page.getByRole('button', { name: '查看笔记' }).click()
    await expect(page.locator('#course-notes-detail').getByRole('heading', { name: title })).toBeVisible()
    await expect(page.locator('#course-notes-detail .course-note-content')).toContainText('缺失值处理')

    await page.getByRole('button', { name: '返回课程表' }).click()
    await expect(page.locator('[data-ct-course-name="数据素养"]')).toBeFocused()
    expect(pageErrors).toEqual([])
  } finally {
    if (noteId !== undefined) {
      const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
      await request.delete(`http://127.0.0.1:${apiPort}/api/course-notes/${noteId}?student_id=demo-001`)
    }
  }
})
