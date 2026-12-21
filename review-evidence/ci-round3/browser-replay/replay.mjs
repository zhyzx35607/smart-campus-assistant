import playwrightTest from '../../../web-h5/node_modules/@playwright/test/index.js'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

const { chromium, expect } = playwrightTest

const outputDirectory = resolve(process.env.REPLAY_OUTPUT_DIR ?? '.')
const baseURL = process.env.REPLAY_BASE_URL ?? 'http://127.0.0.1:4178'
const chromiumPath = process.env.REPLAY_CHROMIUM_PATH
const profileDirectory = resolve(process.env.REPLAY_PROFILE ?? join(outputDirectory, 'chromium-profile'))
const timezoneId = 'Etc/GMT'
const fixturePath = join(outputDirectory, 'source-course-file.txt')
const fixtureContent = 'COURSE-FILE-REPLAY-CONTENT\n'

mkdirSync(outputDirectory, { recursive: true })
mkdirSync(profileDirectory, { recursive: true })
writeFileSync(fixturePath, fixtureContent)

const operations = []
const consoleEntries = []
const pageErrors = []
const networkEntries = []
let activeContext
let activePage
let detectedBrowserVersion = 'unknown'

function now() {
  return new Date().toISOString()
}

function record(name, status, details = {}) {
  operations.push({ timestamp: now(), name, status, ...details })
}

function attachPage(page) {
  page.on('console', (message) => {
    consoleEntries.push({ timestamp: now(), type: message.type(), text: message.text(), url: page.url() })
  })
  page.on('pageerror', (error) => {
    pageErrors.push({ timestamp: now(), message: error.message, stack: error.stack ?? '', url: page.url() })
  })
  page.on('request', (request) => {
    const url = new URL(request.url())
    if (url.protocol === 'http:' && (url.pathname.startsWith('/api/') || url.pathname.startsWith('/@'))) {
      networkEntries.push({ timestamp: now(), kind: 'request', method: request.method(), url: `${url.pathname}${url.search}` })
    }
  })
  page.on('response', (response) => {
    const url = new URL(response.url())
    if (url.protocol === 'http:' && (url.pathname.startsWith('/api/') || url.pathname.startsWith('/@'))) {
      networkEntries.push({ timestamp: now(), kind: 'response', status: response.status(), url: `${url.pathname}${url.search}` })
    }
  })
  page.on('requestfailed', (request) => {
    const url = new URL(request.url())
    networkEntries.push({ timestamp: now(), kind: 'requestfailed', method: request.method(), error: request.failure()?.errorText ?? 'unknown', url: `${url.pathname}${url.search}` })
  })
}

async function screenshot(name) {
  await activePage.screenshot({ path: join(outputDirectory, name), fullPage: true })
}

async function step(name, action, details = {}, screenshotName) {
  record(name, 'started', details)
  try {
    const result = await action()
    record(name, 'passed', { ...details, ...(result ?? {}) })
    if (screenshotName) await screenshot(screenshotName)
    return result
  } catch (error) {
    record(name, 'failed', { ...details, error: error instanceof Error ? error.message : String(error) })
    try { await screenshot(`${screenshotName ?? name}.failed.png`) } catch {}
    throw error
  }
}

async function openContext(traceName) {
  activeContext = await chromium.launchPersistentContext(profileDirectory, {
    acceptDownloads: true,
    headless: true,
    timezoneId,
    ...(chromiumPath ? { executablePath: chromiumPath } : {}),
  })
  activeContext.on('page', attachPage)
  activePage = activeContext.pages()[0] ?? await activeContext.newPage()
  attachPage(activePage)
  detectedBrowserVersion = activeContext.browser()?.version() ?? 'unknown'
  await activeContext.tracing.start({ screenshots: true, snapshots: true, sources: true })
  record('浏览器上下文启动', 'passed', {
    trace: traceName,
    browserVersion: detectedBrowserVersion,
    executablePath: chromiumPath ?? 'Playwright default Chromium',
    profileDirectory,
  })
}

async function closeContext(traceName) {
  await activeContext.tracing.stop({ path: join(outputDirectory, traceName) })
  await activeContext.close()
  activeContext = undefined
  activePage = undefined
}

async function localDateTime(daysFromToday) {
  return activePage.evaluate(({ daysFromToday }) => {
    const date = new Date()
    date.setDate(date.getDate() + daysFromToday)
    date.setHours(23, 59, 0, 0)
    const pad = (value) => String(value).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
  }, { daysFromToday })
}

async function downloadText(button, targetName) {
  const downloadPromise = activePage.waitForEvent('download')
  await button.click()
  const download = await downloadPromise
  const stream = await download.createReadStream()
  if (!stream) throw new Error('下载没有返回可读流')
  const chunks = []
  for await (const chunk of stream) chunks.push(Buffer.from(chunk))
  const content = Buffer.concat(chunks).toString('utf8')
  writeFileSync(join(outputDirectory, targetName), content)
  return content
}

try {
  await openContext('trace-before-restart.zip')

  await step('学习空档：打开课表规划', async () => {
    await activePage.goto(baseURL)
    await activePage.locator('#student').fill('demo-001')
    await activePage.locator('[data-tab="planner"]').click()
    await activePage.locator('#week-start').fill('2026-12-14')
    const monday = activePage.locator('#study-gap-days [data-study-date="2026-12-14"]')
    await expect(monday).toContainText('数据素养')
    await expect(monday).toContainText('09:00')
    await expect(monday).toContainText('10:30')
    return { observed: '2026-12-14 数据素养 09:00–10:30' }
  }, { expected: '显示示例学生周一课程和空档' }, '01-study-gap-baseline.png')

  let studySessionId
  await step('学习空档：保存自习安排', async () => {
    const monday = activePage.locator('#study-gap-days [data-study-date="2026-12-14"]')
    await activePage.locator('#study-gap-range').selectOption('week')
    const freeSlot = monday.locator('.study-gap-free-slot').filter({ hasText: '10:30–22:00' }).locator('[data-add-free-slot]')
    await freeSlot.click()
    const form = activePage.locator('#study-session-form')
    await expect(form.locator('[name="date"]')).toHaveValue('2026-12-14')
    await expect(form.locator('[name="start"]')).toHaveValue('10:30')
    await expect(form.locator('[name="end"]')).toHaveValue('22:00')
    await form.locator('[name="task"]').fill('完成算法习题')
    await form.getByRole('button', { name: '保存计划' }).click()
    const savedPlan = activePage.locator('[data-study-session]').filter({ hasText: '完成算法习题' })
    await expect(savedPlan).toBeVisible()
    await expect(savedPlan.locator('time')).toHaveText('10:30–22:00')
    studySessionId = await savedPlan.getAttribute('data-study-session')
    if (!studySessionId) throw new Error('保存后没有得到自习安排 ID')
    return { observed: '完成算法习题 10:30–22:00', studySessionId }
  }, { expected: '保存后安排出现在课程空档列表' }, '02-study-gap-saved.png')

  await step('学习空档：编辑为冲突时段', async () => {
    const form = activePage.locator('#study-session-form')
    const savedPlan = activePage.locator(`[data-study-session="${studySessionId}"]`)
    await savedPlan.locator('[data-edit-study-session]').click()
    await form.locator('[name="start"]').fill('09:30')
    await form.locator('[name="end"]').fill('10:00')
    await form.getByRole('button', { name: '保存修改' }).click()
    await expect(activePage.locator('#study-session-conflict')).toContainText('数据素养')
    await expect(activePage.locator('#study-session-conflict')).toContainText('冲突')
    await expect(savedPlan.locator('time')).toHaveText('09:30–10:00')
    return { observed: '冲突提示包含数据素养；安排改为 09:30–10:00' }
  }, { expected: '与数据素养重叠时明确提示冲突' }, '03-study-gap-conflict.png')

  await step('学习空档：改为无冲突并刷新复核', async () => {
    const form = activePage.locator('#study-session-form')
    const savedPlan = activePage.locator(`[data-study-session="${studySessionId}"]`)
    await savedPlan.locator('[data-edit-study-session]').click()
    await form.locator('[name="start"]').fill('10:30')
    await form.locator('[name="end"]').fill('11:30')
    await form.getByRole('button', { name: '保存修改' }).click()
    await expect(activePage.locator('#study-session-conflict')).toBeEmpty()
    await expect(savedPlan.locator('time')).toHaveText('10:30–11:30')
    await activePage.reload({ waitUntil: 'commit' })
    await activePage.locator('[data-tab="planner"]').click()
    await activePage.locator('#week-start').fill('2026-12-14')
    const persistedPlan = activePage.locator(`[data-study-session="${studySessionId}"]`)
    await expect(persistedPlan).toContainText('完成算法习题')
    await expect(persistedPlan.locator('time')).toHaveText('10:30–11:30')
    await expect(activePage.locator('#study-session-conflict')).toBeEmpty()
    return { observed: '刷新后仍为完成算法习题 10:30–11:30，冲突为空' }
  }, { expected: '无冲突安排保存后刷新保持' }, '04-study-gap-after-reload.png')

  let assignmentTitle
  await step('课程资料：建立可关联作业', async () => {
    await activePage.goto(`${baseURL}/?route=coursework`)
    assignmentTitle = `课程资料浏览器复验-${Date.now()}`
    const form = activePage.locator('#coursework-form')
    await form.locator('[name="course"]').selectOption({ label: '数据素养' })
    await form.locator('[name="title"]').fill(assignmentTitle)
    await form.locator('[name="due_at"]').fill(await localDateTime(5))
    await form.locator('[name="notes"]').fill('课程资料关联浏览器复验')
    await form.locator('#coursework-save').click()
    await expect(activePage.locator('#coursework [data-coursework-feedback]')).toContainText('作业已保存。', { timeout: 15_000 })
    return { observed: assignmentTitle }
  }, { expected: '新建数据素养课程作业供资料关联' }, '05-course-file-assignment.png')

  await step('课程资料：上传讲义并填写备注', async () => {
    await activePage.locator('nav [data-tab="class-calendar"]').click()
    const course = activePage.locator('#ct-personal-courses [data-ct-course-files="数据素养"]')
    await expect(course).toBeVisible()
    await course.click()
    await expect(activePage.locator('#course-files')).toBeVisible()
    await expect(activePage.locator('#course-files-course')).toHaveValue('数据素养')
    const form = activePage.locator('#course-files-form')
    await form.locator('[name="file"]').setInputFiles(fixturePath)
    await form.locator('[name="kind"]').selectOption({ label: '讲义' })
    await form.locator('[name="note"]').fill('第二章重点')
    await form.getByRole('button', { name: '添加资料' }).click()
    const file = activePage.locator('#course-files-list [data-course-file]').filter({ hasText: 'source-course-file.txt' })
    await expect(file).toContainText('讲义')
    await expect(file).toContainText('第二章重点')
    const fileId = await file.getAttribute('data-course-file')
    if (!fileId) throw new Error('上传后没有得到课程资料 ID')
    return { observed: 'source-course-file.txt / 讲义 / 第二章重点', fileId }
  }, { expected: '数据素养资料列表显示文件、类型和备注' }, '06-course-file-uploaded.png')

  const fileLocator = () => activePage.locator('#course-files-list [data-course-file]').filter({ hasText: 'source-course-file.txt' })
  const fileId = await fileLocator().getAttribute('data-course-file')
  await step('课程资料：关联到课程作业', async () => {
    await activePage.locator('nav [data-tab="coursework"]').click()
    const assignment = activePage.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
    await expect(assignment).toBeVisible()
    const details = assignment.locator('[data-coursework-files]')
    await details.locator('summary').click()
    await details.locator(`[data-coursework-file-select="${fileId}"]`).check()
    await details.locator('[data-coursework-file-save]').click()
    await expect(activePage.locator('#coursework [data-coursework-feedback]')).toContainText('课程资料关联已保存。')
    await expect(details.locator('summary')).toContainText('关联课程资料（1）')
    return { observed: '关联课程资料（1）' }
  }, { expected: '资料关联保存成功且作业显示 1 个关联资料' }, '07-course-file-linked.png')

  await closeContext('trace-before-restart.zip')
  await openContext('trace-after-restart.zip')

  await step('课程资料：重启同一 Chromium profile 后恢复文件', async () => {
    await activePage.goto(`${baseURL}/?route=coursework`)
    await activePage.locator('nav [data-tab="class-calendar"]').click()
    await activePage.locator('#ct-personal-courses [data-ct-course-files="数据素养"]').click()
    await expect(activePage.locator('#course-files')).toBeVisible()
    const savedFile = activePage.locator('#course-files-list [data-course-file]').filter({ hasText: 'source-course-file.txt' })
    await expect(savedFile).toContainText('讲义')
    await expect(savedFile).toContainText('第二章重点')
    const downloaded = await downloadText(savedFile.locator('[data-course-file-open]'), 'downloaded-course-file.txt')
    expect(downloaded).toBe(fixtureContent)
    return { observed: '重启后文件、讲义、第二章重点均恢复，下载内容匹配' }
  }, { expected: '同一 profile 的 IndexedDB 资料重启后保留' }, '08-course-file-after-restart.png')

  await step('课程资料：重启后核对作业关联及下载', async () => {
    await activePage.locator('nav [data-tab="coursework"]').click()
    const assignment = activePage.locator('#coursework-groups [data-coursework]').filter({ hasText: assignmentTitle })
    const details = assignment.locator('[data-coursework-files]')
    await expect(details.locator('summary')).toContainText('关联课程资料（1）')
    await details.locator('summary').click()
    const linkedFile = details.locator(`[data-course-file-open="${fileId}"]`)
    await expect(linkedFile).toBeVisible()
    const downloaded = await downloadText(linkedFile, 'downloaded-linked-course-file.txt')
    expect(downloaded).toBe(fixtureContent)
    return { observed: '作业关联数量为 1，关联文件下载内容匹配' }
  }, { expected: '作业关联在重启后保留并可打开原文件' }, '09-course-file-linked-after-restart.png')

  await step('课程笔记：创建并编辑数据素养笔记', async () => {
    const courseCalendar = activePage.waitForResponse((response) => response.request().method() === 'GET' && new URL(response.url()).pathname === '/api/course-calendar')
    await activePage.goto(`${baseURL}/?route=class-timetable#student_id=demo-001`)
    const notesButton = activePage.locator('[data-course-notes-for="数据素养"]')
    await expect(notesButton).toBeVisible()
    expect((await courseCalendar).ok()).toBe(true)
    await notesButton.click()
    await expect(activePage.locator('#course-notes-course')).toHaveValue('数据素养')
    const title = `课堂笔记浏览器复验-${Date.now()}`
    const form = activePage.locator('#course-notes-form')
    await activePage.locator('#course-notes-create').click()
    await form.locator('[name="title"]').fill(title)
    await form.locator('[name="date"]').fill('2026-12-10')
    await form.locator('[name="content"]').fill('初稿记录：数据清洗流程。')
    await form.getByRole('button', { name: '保存笔记' }).click()
    await expect(activePage.locator('#course-notes-detail .course-note-content')).toHaveText('初稿记录：数据清洗流程。')
    await activePage.getByRole('button', { name: '编辑' }).click()
    await form.locator('[name="content"]').fill('修订记录：数据清洗、缺失值处理和字段校验。')
    await form.getByRole('button', { name: '保存笔记' }).click()
    await expect(activePage.locator('#course-notes-detail .course-note-content')).toHaveText('修订记录：数据清洗、缺失值处理和字段校验。')
    return { observed: `${title}；修订记录：数据清洗、缺失值处理和字段校验。`, title }
  }, { expected: '数据素养课堂笔记可创建、编辑并显示正确课程归属' }, '10-course-note-edited.png')

  const noteTitle = operations.find((item) => item.name === '课程笔记：创建并编辑数据素养笔记' && item.status === 'passed')?.title
  await step('课程笔记：按课程和关键词筛选并重新打开', async () => {
    await activePage.getByRole('button', { name: '返回搜索结果' }).click()
    const otherCourseResponse = activePage.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET' && url.pathname === '/api/course-notes' && url.searchParams.get('course') === '星图设计'
    })
    await activePage.locator('#course-notes-course').selectOption({ label: '星图设计' })
    expect((await otherCourseResponse).ok()).toBe(true)
    await expect(activePage.locator('#course-notes-list [data-course-note]')).toHaveCount(0)
    const courseFilterResponse = activePage.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET' && url.pathname === '/api/course-notes' && url.searchParams.get('course') === '数据素养'
    })
    await activePage.locator('#course-notes-course').selectOption({ label: '数据素养' })
    expect((await courseFilterResponse).ok()).toBe(true)
    await expect(activePage.locator('#course-notes-list [data-course-note]')).toHaveCount(1)
    await activePage.locator('#course-notes-keyword').fill('缺失值处理')
    const keywordResponse = activePage.waitForResponse((response) => {
      const url = new URL(response.url())
      return response.request().method() === 'GET' && url.pathname === '/api/course-notes' && url.searchParams.get('course') === '数据素养' && url.searchParams.get('keyword') === '缺失值处理'
    })
    await activePage.getByRole('button', { name: '搜索' }).click()
    expect((await keywordResponse).ok()).toBe(true)
    await expect(activePage.locator('#course-notes-list [data-course-note]')).toHaveCount(1)
    await activePage.getByRole('button', { name: '查看笔记' }).click()
    await expect(activePage.locator('#course-notes-detail').getByRole('heading', { name: noteTitle })).toBeVisible()
    await expect(activePage.locator('#course-notes-detail')).toContainText('数据素养')
    await expect(activePage.locator('#course-notes-detail .course-note-content')).toContainText('缺失值处理')
    return { observed: '星图设计为空；数据素养+缺失值处理返回 1 条并可重新打开' }
  }, { expected: '课程筛选、关键词筛选和笔记重开均正确' }, '11-course-note-filtered-reopened.png')

  await step('课程笔记：返回课表核对课程焦点', async () => {
    await activePage.getByRole('button', { name: '返回课程表' }).click()
    await expect(activePage.locator('[data-ct-course-name="数据素养"]')).toBeFocused()
    return { observed: '返回课表后焦点位于数据素养课程' }
  }, { expected: '从笔记返回时保留正确课程归属' }, '12-course-note-course-focus.png')

  await closeContext('trace-after-restart.zip')
} catch (error) {
  record('浏览器复验总结果', 'failed', { error: error instanceof Error ? error.stack ?? error.message : String(error) })
  if (activeContext) {
    try { await closeContext('trace-failed.zip') } catch {}
  }
  throw error
} finally {
  writeFileSync(join(outputDirectory, 'operations.json'), `${JSON.stringify(operations, null, 2)}\n`)
  writeFileSync(join(outputDirectory, 'console.log'), `${consoleEntries.map((entry) => JSON.stringify(entry)).join('\n')}\n`)
  writeFileSync(join(outputDirectory, 'pageerror.log'), `${pageErrors.map((entry) => JSON.stringify(entry)).join('\n')}\n`)
  writeFileSync(join(outputDirectory, 'network.log'), `${networkEntries.map((entry) => JSON.stringify(entry)).join('\n')}\n`)
  writeFileSync(join(outputDirectory, 'browser-version.txt'), `browser=${detectedBrowserVersion}\nexecutable=${chromiumPath ?? 'Playwright default Chromium'}\ntimezone=${timezoneId}\n`)
}

