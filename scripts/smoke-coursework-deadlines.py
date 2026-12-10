#!/usr/bin/env python3
"""通过真实 API 和学生网页验证课程作业截止时间流程。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web-h5"


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


NODE_SMOKE = r"""
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from '@playwright/test'

const [apiUrl, webUrl, databasePath] = process.argv.slice(1)
const root = process.env.SMOKE_ROOT
const apiPort = new URL(apiUrl).port
const apiEnvironment = { ...process.env, CAMPUS_DB_PATH: databasePath, CAMPUS_CORS_ORIGINS: new URL(webUrl).origin }
const utcHour = new Date().getUTCHours()
const timezoneOffset = ((12 - utcHour + 24) % 24) > 14 ? ((12 - utcHour + 24) % 24) - 24 : (12 - utcHour + 24) % 24
const browserTimezone = timezoneOffset === 0 ? 'Etc/GMT' : `Etc/GMT${timezoneOffset < 0 ? '+' : '-'}${Math.abs(timezoneOffset)}`
let api
let vite
let browser
let context
let page
let apiOutput = ''
let viteOutput = ''

function startApi() {
  api = spawn(process.env.SMOKE_PYTHON || 'python3', ['-m', 'uvicorn', 'server.main:app', '--host', '127.0.0.1', '--port', apiPort], {
    cwd: root, env: apiEnvironment, stdio: ['ignore', 'pipe', 'pipe'],
  })
  api.stdout.on('data', chunk => { apiOutput += chunk.toString() })
  api.stderr.on('data', chunk => { apiOutput += chunk.toString() })
}

async function waitForUrl(url, process, description) {
  const deadline = Date.now() + 45_000
  while (Date.now() < deadline) {
    if (process.exitCode !== null) throw new Error(`${description} 尚未就绪就已停止。\n${apiOutput}${viteOutput}`)
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {}
    await delay(250)
  }
  throw new Error(`等待 ${description} 就绪超时。\n${apiOutput}${viteOutput}`)
}

async function stopApi() {
  if (!api || api.exitCode !== null) return
  const exited = new Promise(resolve => api.once('exit', resolve))
  api.kill('SIGTERM')
  await Promise.race([exited, delay(5_000)])
  if (api.exitCode === null) api.kill('SIGKILL')
}

async function stopVite() {
  if (!vite || vite.exitCode !== null) return
  const exited = new Promise(resolve => vite.once('exit', resolve))
  vite.kill('SIGTERM')
  await Promise.race([exited, delay(5_000)])
  if (vite.exitCode === null) vite.kill('SIGKILL')
}

async function closeWithin(operation, timeout = 5_000) {
  let timer
  try {
    await Promise.race([
      operation().catch(() => {}),
      new Promise(resolve => { timer = setTimeout(resolve, timeout) }),
    ])
  } finally {
    clearTimeout(timer)
  }
}

async function localDeadline(days, hour, minute) {
  return page.evaluate(({ days, hour, minute }) => {
    const value = new Date()
    value.setDate(value.getDate() + days)
    value.setHours(hour, minute, 0, 0)
    const pad = number => String(number).padStart(2, '0')
    return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}T${pad(value.getHours())}:${pad(value.getMinutes())}`
  }, { days, hour, minute })
}

async function calendarUtc(wallDateTime) {
  return page.evaluate(value => new Date(value).toISOString().replace(/[-:]/g, '').replace('.000Z', 'Z'), wallDateTime)
}

async function createCoursework(title, course, dueAt, submitUrl = '') {
  const form = page.locator('#coursework-form')
  const courseField = form.locator('[name="course"]')
  if (await courseField.evaluate(element => element.tagName === 'SELECT')) {
    await courseField.selectOption({ label: course })
  } else {
    await courseField.fill(course)
  }
  await form.locator('[name="title"]').fill(title)
  await form.locator('[name="due_at"]').fill(dueAt)
  await form.locator('[name="notes"]').fill(`冒烟验收：${title}`)
  if (submitUrl) await form.locator('[name="submit_url"]').fill(submitUrl)
  await form.locator('button[type="submit"]').click()
  const card = page.locator('#coursework-app [data-coursework]').filter({ hasText: title })
  await card.waitFor({ state: 'visible' })
  return card
}

async function assertGroupTitles(group, expected) {
  const cards = page.locator(`#home-coursework-list [data-coursework-group="${group}"] [data-coursework]`)
  const titles = await cards.evaluateAll(elements => elements.map(element => element.querySelector('[data-coursework-title], h3, h4')?.textContent?.trim() ?? element.textContent?.trim() ?? ''))
  assert.deepEqual(titles, expected, `首页 ${group} 分组中的作业应按截止时间排序`)
}

async function setCourseFilter(selector, course) {
  const filter = page.locator(selector)
  await filter.waitFor({ state: 'visible' })
  const tag = await filter.evaluate(element => element.tagName)
  if (tag === 'SELECT') await filter.selectOption({ label: course })
  else await filter.fill(course)
}

async function clearCourseFilter(selector) {
  const filter = page.locator(selector)
  const tag = await filter.evaluate(element => element.tagName)
  if (tag === 'SELECT') {
    const allOption = await filter.locator('option').evaluateAll(options => options.find(option => /全部|所有/.test(option.textContent ?? ''))?.textContent?.trim())
    assert.ok(allOption, `${selector} 应提供查看所有课程的选项`)
    await filter.selectOption({ label: allOption })
  } else {
    await filter.fill('')
  }
}

try {
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, 'FastAPI')
  console.log('阶段 1/8：FastAPI 已启动。')
  vite = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', new URL(webUrl).port, '--strictPort'], {
    cwd: process.env.SMOKE_WEB,
    env: { ...process.env, VITE_API_BASE_URL: apiUrl },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  vite.stdout.on('data', chunk => { viteOutput += chunk.toString() })
  vite.stderr.on('data', chunk => { viteOutput += chunk.toString() })
  await waitForUrl(webUrl, vite, 'Vite')
  console.log('阶段 2/8：学生端已启动。')

  browser = await chromium.launch({ headless: true })
  context = await browser.newContext({ timezoneId: browserTimezone })
  await context.route('https://example.edu/**', route => route.fulfill({
    status: 200,
    contentType: 'text/html; charset=utf-8',
    body: '<!doctype html><html lang="zh-CN"><title>作业提交入口</title><p>提交链接已打开。</p></html>',
  }))
  page = await context.newPage()
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(error.message))
  await page.goto(webUrl)
  try {
    await page.locator('#home-coursework-list').waitFor({ state: 'visible' })
  } catch (error) {
    const state = await page.evaluate(() => ({
      url: location.href,
      title: document.title,
      chatHidden: document.querySelector('#chat')?.hidden,
      root: document.querySelector('#home-coursework')?.outerHTML,
    }))
    console.error('首页课程作业区域未显示：', JSON.stringify({ ...state, errors: pageErrors }))
    throw error
  }
  await page.locator('[data-tab="coursework"]').click()
  await page.locator('#coursework-app').waitFor({ state: 'visible' })
  const form = page.locator('#coursework-form')
  await form.locator('[name="course"]').waitFor({ state: 'visible' })
  await page.waitForFunction(() => {
    const field = document.querySelector('#coursework-form [name="course"]')
    if (!field) return false
    const names = field instanceof HTMLSelectElement
      ? Array.from(field.options).map(option => option.textContent?.trim() ?? '')
      : field instanceof HTMLInputElement && field.list
        ? Array.from(field.list.options).map(option => option.value)
        : []
    return names.includes('数据素养') && names.includes('星图设计')
  }, undefined, { timeout: 20_000 })
  const availableCourses = await form.locator('[name="course"]').evaluate(element => {
    if (element.tagName === 'SELECT') return Array.from(element.options).map(option => option.textContent?.trim() ?? '')
    const listId = element.getAttribute('list')
    return listId ? Array.from(document.querySelectorAll(`#${CSS.escape(listId)} option`)).map(option => option.value) : []
  })
  for (const course of ['数据素养', '星图设计']) {
    assert.ok(availableCourses.includes(course), `应可选择个人课程 ${course}，实际课程为 ${availableCourses}`)
  }
  console.log('阶段 3/8：个人课程已加载。')

  const overdueAt = await localDeadline(-1, 18, 0)
  const overdueSecondAt = await localDeadline(-1, 21, 0)
  const todayFirstAt = await localDeadline(0, 18, 0)
  const todaySecondAt = await localDeadline(0, 20, 0)
  const sevenDaysAt = await localDeadline(7, 12, 0)
  const editedAt = await localDeadline(3, 11, 0)
  await createCoursework('SMOKE：逾期作业', '星图设计', overdueAt)
  await createCoursework('SMOKE：另一门逾期', '数据素养', overdueSecondAt)
  await createCoursework('SMOKE：今天较晚', '星图设计', todaySecondAt, 'https://example.edu/submit/coursework')
  await createCoursework('SMOKE：今天较早', '数据素养', todayFirstAt)
  await createCoursework('SMOKE：七天后', '数据素养', sevenDaysAt)
  await createCoursework('SMOKE：待删除', '星图设计', await localDeadline(2, 10, 0))
  console.log('阶段 4/8：今天、未来七天和两门课程的逾期作业已录入。')

  await page.locator('[data-tab="chat"]').click()
  await assertGroupTitles('today', ['SMOKE：今天较早', 'SMOKE：今天较晚'])
  await assertGroupTitles('upcoming', ['SMOKE：待删除', 'SMOKE：七天后'])
  await assertGroupTitles('overdue', ['SMOKE：逾期作业', 'SMOKE：另一门逾期'])
  await setCourseFilter('#home-course-filter', '数据素养')
  await assertGroupTitles('today', ['SMOKE：今天较早'])
  await assertGroupTitles('upcoming', ['SMOKE：七天后'])
  await assertGroupTitles('overdue', ['SMOKE：另一门逾期'])
  await clearCourseFilter('#home-course-filter')
  await assertGroupTitles('today', ['SMOKE：今天较早', 'SMOKE：今天较晚'])
  await assertGroupTitles('overdue', ['SMOKE：逾期作业', 'SMOKE：另一门逾期'])
  console.log('阶段 5/8：首页分组排序及今天、未来七天、逾期课程筛选已通过。')

  await page.locator('[data-tab="coursework"]').click()
  await page.locator('#coursework-course-filter').selectOption({ label: '星图设计' })
  const managementCards = page.locator('#coursework-app [data-coursework]')
  assert.ok((await managementCards.allTextContents()).every(text => text.includes('星图设计')), '管理页面筛选后应只显示所选课程的作业')
  await clearCourseFilter('#coursework-course-filter')

  const linkCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const submissionLink = linkCard.locator('[data-coursework-link]')
  assert.equal(await submissionLink.getAttribute('href'), 'https://example.edu/submit/coursework')
  const popupPromise = context.waitForEvent('page', { timeout: 10_000 })
  await submissionLink.click()
  const popup = await popupPromise
  await popup.waitForURL('https://example.edu/submit/coursework', { timeout: 10_000 })
  assert.equal(popup.url(), 'https://example.edu/submit/coursework', '提交链接应打开录入的目标地址')
  await popup.close()

  const editable = await createCoursework('SMOKE：编辑前', '数据素养', editedAt)
  await editable.locator('[data-coursework-edit]').click()
  await form.locator('[name="title"]').fill('SMOKE：编辑后')
  await form.locator('[name="notes"]').fill('已在学生页面修改')
  await form.locator('button[type="submit"]').click()
  await page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：编辑后' }).waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：编辑后' }).count(), 1, '编辑后应显示作业的新标题')

  const removable = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：待删除' })
  page.once('dialog', dialog => dialog.accept())
  await removable.locator('[data-coursework-delete]').click()
  await removable.waitFor({ state: 'detached' })
  console.log('阶段 6/8：提交链接、作业编辑与删除已通过。')

  await page.locator('[data-tab="chat"]').click()
  const completionCard = page.locator('#home-coursework-list [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const completion = completionCard.locator('[data-coursework-complete]')
  await completion.check()
  const homeCompletedCard = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await homeCompletedCard.waitFor({ state: 'visible' })
  await assertGroupTitles('today', ['SMOKE：今天较早'])
  await page.reload()
  await page.locator('[data-tab="chat"]').click()
  const completedAfterReload = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await completedAfterReload.waitFor({ state: 'visible' })
  assert.equal(await completedAfterReload.locator('[data-coursework-complete]').isChecked(), true, '刷新后首页应保留作业完成状态')

  await stopApi()
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, '重启后的 FastAPI')
  await page.reload()
  await page.locator('[data-tab="coursework"]').click()
  const editedAfterRestart = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：编辑后' })
  await editedAfterRestart.waitFor({ state: 'visible' })
  assert.ok((await editedAfterRestart.innerText()).includes('已在学生页面修改'), '重启后应保留编辑内容')
  assert.equal(await page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：待删除' }).count(), 0, '删除后重启也不应恢复作业')
  await page.locator('[data-tab="chat"]').click()
  const completedAfterRestart = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await completedAfterRestart.waitFor({ state: 'visible' })
  assert.equal(await completedAfterRestart.locator('[data-coursework-complete]').isChecked(), true, '重启后首页应保留作业完成状态')
  await completedAfterRestart.locator('[data-coursework-complete]').uncheck()
  await page.locator('#home-coursework-list [data-coursework-group="today"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' }).waitFor({ state: 'visible' })
  await assertGroupTitles('today', ['SMOKE：今天较早', 'SMOKE：今天较晚'])
  await page.reload()
  await page.locator('[data-tab="chat"]').click()
  await page.locator('#home-coursework-list [data-coursework-group="today"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' }).waitFor({ state: 'visible' })

  const overdueCard = page.locator('#home-coursework-list [data-coursework-group="overdue"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' })
  await overdueCard.locator('[data-coursework-complete]').check()
  const completedOverdue = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' })
  await completedOverdue.waitFor({ state: 'visible' })
  await assertGroupTitles('overdue', ['SMOKE：另一门逾期'])
  await completedOverdue.locator('[data-coursework-complete]').uncheck()
  await page.locator('#home-coursework-list [data-coursework-group="overdue"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' }).waitFor({ state: 'visible' })
  await assertGroupTitles('overdue', ['SMOKE：逾期作业', 'SMOKE：另一门逾期'])
  await page.reload()
  await page.locator('[data-tab="chat"]').click()
  await page.locator('#home-coursework-list [data-coursework-group="overdue"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' }).waitFor({ state: 'visible' })
  await assertGroupTitles('overdue', ['SMOKE：逾期作业', 'SMOKE：另一门逾期'])
  console.log('阶段 7/8：完成状态、刷新、后端重启、重新打开及逾期状态恢复已通过。')

  await setCourseFilter('#home-course-filter', '数据素养')
  const downloadPromise = page.waitForEvent('download', { timeout: 10_000 }).catch(async error => {
    const feedbackText = await page.locator('#home-coursework [data-coursework-feedback]').innerText()
    const visible = await page.locator('#home-coursework [data-export-coursework]').isVisible()
    throw new Error(`首页日历导出未触发下载（按钮可见：${visible}；页面反馈：${feedbackText || '无'}）。${error.message}`)
  })
  await page.locator('#home-coursework [data-export-coursework]').click()
  const download = await downloadPromise
  assert.equal(download.suggestedFilename(), 'coursework-deadlines.ics', '首页应下载 ICS 日历文件')
  const calendar = await readFile(await download.path(), 'utf8')
  const events = calendar.split('BEGIN:VEVENT\r\n').slice(1).map(event => event.split('\r\nEND:VEVENT')[0])
  assert.equal(events.length, 4, '选择数据素养后应只导出该课程的四项保留作业')
  assert.ok(!calendar.includes('星图设计'), '导出的数据素养日历不应包含其他课程')
  const expectedEvents = [
    ['SMOKE：另一门逾期', overdueSecondAt],
    ['SMOKE：今天较早', todayFirstAt],
    ['SMOKE：七天后', sevenDaysAt],
    ['SMOKE：编辑后', editedAt],
  ]
  for (const [title, dueAt] of expectedEvents) {
    const event = events.find(value => value.includes(`SUMMARY:作业截止：${title}`))
    assert.ok(event, `ICS 应包含作业 ${title}`)
    assert.ok(event.includes('DESCRIPTION:课程：数据素养'), `${title} 的 ICS 描述应包含课程名称`)
    assert.ok(event.includes(`DTSTART:${await calendarUtc(dueAt)}`), `${title} 的 ICS 截止时间应按浏览器时区换算为 UTC`)
  }
  console.log('阶段 8/8：后端重启后按课程下载 ICS，事件标题、课程描述、截止时间及 UTC 时区转换均通过。')

  assert.deepEqual(pageErrors, [], '学生页面不应出现浏览器错误')
  process.stdout.write('两门课程的截止分组、排序筛选、链接、编辑删除、首页完成重新打开、重启持久化及 ICS 导出均通过。\n')
} finally {
  if (context) await closeWithin(() => context.close())
  if (browser) await closeWithin(() => browser.close())
  await stopApi()
  await stopVite()
}
"""


def main() -> int:
    if not (WEB / "node_modules" / "@playwright" / "test").is_dir():
        print("请先在 web-h5 目录运行 npm ci。", file=sys.stderr)
        return 2
    if not shutil.which("python3"):
        print("未找到 python3。", file=sys.stderr)
        return 2

    api_port = free_port()
    web_port = free_port()
    environment = os.environ.copy()
    with tempfile.TemporaryDirectory(prefix="coursework-deadlines-smoke-", dir=ROOT) as data_directory:
        browser_store = WEB / ".playwright-cache"
        command_environment = {
            **environment,
            "SMOKE_ROOT": str(ROOT),
            "SMOKE_WEB": str(WEB),
            "SMOKE_PYTHON": sys.executable,
            "TMPDIR": data_directory,
            "PLAYWRIGHT_BROWSERS_PATH": str(browser_store),
        }
        if not list(browser_store.glob("chromium-*/chrome-linux/chrome")) and not list(
            browser_store.glob("chromium_headless_shell-*/chrome-linux/headless_shell")
        ):
            try:
                subprocess.run(
                    ["npx", "playwright", "install", "chromium"],
                    cwd=WEB, env=command_environment, check=True, text=True,
                )
            except subprocess.CalledProcessError as error:
                print(f"Playwright Chromium 安装失败，退出码 {error.returncode}。", file=sys.stderr)
                return error.returncode or 1
        command = [
            "node", "--input-type=module", "-e", NODE_SMOKE,
            f"http://127.0.0.1:{api_port}", f"http://127.0.0.1:{web_port}/",
            str(Path(data_directory) / "campus.sqlite3"),
        ]
        try:
            subprocess.run(command, cwd=WEB, env=command_environment, check=True, text=True, timeout=240)
            print("课程作业真实应用冒烟验证通过。")
            return 0
        except subprocess.CalledProcessError as error:
            if error.stdout:
                print(error.stdout, file=sys.stderr, end="")
            if error.stderr:
                print(error.stderr, file=sys.stderr, end="")
            print(f"课程作业真实应用冒烟验证失败，退出码 {error.returncode}。", file=sys.stderr)
            return error.returncode or 1
        except subprocess.TimeoutExpired as error:
            print(f"课程作业真实应用冒烟验证超时。\n{error.stderr or ''}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
