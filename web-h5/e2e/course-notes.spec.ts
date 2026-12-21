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

    const title = `课堂笔记实跑-${Date.now()} 标题限定词`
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
    const noteContent = `${'基础知识复习。'.repeat(180)}首次缺失值处理记录。${'扩展讨论。'.repeat(260)}第二次缺失值处理分析。收尾。`
    await noteForm.locator('[name="content"]').fill(noteContent)
    await noteForm.getByRole('button', { name: '保存笔记' }).click()
    await expect(page.locator('#course-notes-detail .course-note-content'))
      .toHaveText(noteContent)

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
    await expect(page.locator('#course-notes-summary')).toContainText('数据素养 · 共 1 条笔记')

    await page.locator('#course-notes-keyword').fill('绝无匹配关键词')
    const noMatchResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '数据素养'
        && url.searchParams.get('keyword') === '绝无匹配关键词'
    })
    await page.getByRole('button', { name: '搜索' }).click()
    expect((await noMatchResponse).ok()).toBe(true)
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(0)
    await expect(page.locator('#course-notes-summary')).toContainText('找到 0 条笔记')
    await expect(page.locator('#course-notes-list')).toContainText('没有找到符合条件的笔记')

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
    await expect(page.locator('#course-notes-summary')).toContainText('找到 1 条笔记')
    const snippet = page.locator('[data-course-note-snippet]')
    await expect(snippet.locator('mark')).toHaveCount(1)
    await expect(snippet.locator('mark')).toHaveText('缺失值处理')
    await expect(snippet).not.toContainText('第二次缺失值处理分析')

    const detailResponsePromise = page.waitForResponse((response) =>
      response.request().method() === 'GET'
      && new URL(response.url()).pathname === `/api/course-notes/${noteId}`,
    )
    await page.getByRole('button', { name: '查看笔记' }).click()
    const detailResponse = await detailResponsePromise
    expect(detailResponse.ok()).toBe(true)
    expect((await detailResponse.json()).item.content).toBe(noteContent)
    await expect(page.locator('#course-notes-detail').getByRole('heading', { name: title })).toBeVisible()
    const detailContent = page.locator('#course-notes-detail .course-note-content')
    await expect(detailContent).toHaveText(noteContent)
    const bodyMatches = detailContent.locator('[data-note-match]')
    await expect(bodyMatches).toHaveCount(2)
    const firstBodyMatch = bodyMatches.first()
    await expect(firstBodyMatch).toHaveText('缺失值处理')
    await expect(firstBodyMatch).toBeFocused()
    const matchBounds = await firstBodyMatch.evaluate((target) => {
      const bounds = target.getBoundingClientRect()
      return { top: bounds.top, height: bounds.height, viewportHeight: window.innerHeight }
    })
    expect(Math.abs(matchBounds.top + matchBounds.height / 2 - matchBounds.viewportHeight / 2)).toBeLessThan(100)

    await page.getByRole('button', { name: '返回搜索结果' }).click()
    await page.locator('#course-notes-keyword').fill('标题限定词')
    const titleKeywordResponse = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '数据素养'
        && url.searchParams.get('keyword') === '标题限定词'
    })
    await page.getByRole('button', { name: '搜索' }).click()
    expect((await titleKeywordResponse).ok()).toBe(true)
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(1)
    await expect(page.locator('#course-notes-list h3 mark')).toHaveText('标题限定词')
    await expect(page.locator('[data-course-note-snippet] mark')).toHaveText('标题限定词')
    const titleDetailResponsePromise = page.waitForResponse((response) =>
      response.request().method() === 'GET'
      && new URL(response.url()).pathname === `/api/course-notes/${noteId}`,
    )
    await page.getByRole('button', { name: '查看笔记' }).click()
    const titleDetailResponse = await titleDetailResponsePromise
    expect((await titleDetailResponse.json()).item.content).toBe(noteContent)
    const titleMatch = page.locator('#course-notes-detail h3 [data-note-match]')
    await expect(titleMatch).toHaveText('标题限定词')
    await expect(titleMatch).toBeFocused()
    await expect(page.locator('#course-notes-detail .course-note-content [data-note-match]')).toHaveCount(0)
    await expect(page.locator('#course-notes-detail .course-note-content')).toHaveText(noteContent)

    await page.getByRole('button', { name: '返回搜索结果' }).click()
    const clearResponsePromise = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET'
        && url.pathname === '/api/course-notes'
        && url.searchParams.get('course') === '数据素养'
        && !url.searchParams.has('keyword')
    })
    await page.locator('#course-notes-clear').click()
    expect((await clearResponsePromise).ok()).toBe(true)
    await expect(page.locator('#course-notes-keyword')).toHaveValue('')
    await expect(page.locator('#course-notes-course')).toHaveValue('数据素养')
    await expect(page.locator('#course-notes-list [data-course-note]')).toHaveCount(1)
    await expect(page.locator('#course-notes-summary')).toContainText('数据素养 · 共 1 条笔记')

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
