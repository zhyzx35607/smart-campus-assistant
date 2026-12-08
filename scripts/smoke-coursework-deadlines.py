#!/usr/bin/env python3
"""Run the student coursework deadline flow against a real API and H5 app."""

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
    if (process.exitCode !== null) throw new Error(`${description} stopped before it became available.\n${apiOutput}${viteOutput}`)
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {}
    await delay(250)
  }
  throw new Error(`Timed out waiting for ${description}.\n${apiOutput}${viteOutput}`)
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
  assert.deepEqual(titles, expected, `${group} home assignments should be ordered by deadline`)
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
    assert.ok(allOption, `${selector} should have an all-courses option`)
    await filter.selectOption({ label: allOption })
  } else {
    await filter.fill('')
  }
}

try {
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, 'FastAPI')
  console.log('阶段 1/7：FastAPI 已启动。')
  vite = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', new URL(webUrl).port, '--strictPort'], {
    cwd: process.env.SMOKE_WEB,
    env: { ...process.env, VITE_API_BASE_URL: apiUrl },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  vite.stdout.on('data', chunk => { viteOutput += chunk.toString() })
  vite.stderr.on('data', chunk => { viteOutput += chunk.toString() })
  await waitForUrl(webUrl, vite, 'Vite')
  console.log('阶段 2/7：学生端已启动。')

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
    console.error('Homepage coursework area did not become visible:', JSON.stringify({ ...state, errors: pageErrors }))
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
    assert.ok(availableCourses.includes(course), `personal course ${course} should be available, got ${availableCourses}`)
  }
  console.log('阶段 3/7：个人课程已加载。')

  const overdueAt = await localDeadline(-1, 18, 0)
  const todayFirstAt = await localDeadline(0, 18, 0)
  const todaySecondAt = await localDeadline(0, 20, 0)
  const sevenDaysAt = await localDeadline(7, 12, 0)
  await createCoursework('SMOKE：逾期作业', '星图设计', overdueAt)
  await createCoursework('SMOKE：今天较晚', '星图设计', todaySecondAt, 'https://example.edu/submit/coursework')
  await createCoursework('SMOKE：今天较早', '数据素养', todayFirstAt)
  await createCoursework('SMOKE：七天后', '数据素养', sevenDaysAt)
  await createCoursework('SMOKE：待删除', '星图设计', await localDeadline(2, 10, 0))
  console.log('阶段 4/7：今天、七天内和逾期作业已录入。')

  await page.locator('[data-tab="chat"]').click()
  await assertGroupTitles('today', ['SMOKE：今天较早', 'SMOKE：今天较晚'])
  await assertGroupTitles('upcoming', ['SMOKE：待删除', 'SMOKE：七天后'])
  await assertGroupTitles('overdue', ['SMOKE：逾期作业'])
  await setCourseFilter('#home-course-filter', '数据素养')
  await assertGroupTitles('today', ['SMOKE：今天较早'])
  await assertGroupTitles('upcoming', ['SMOKE：七天后'])
  await clearCourseFilter('#home-course-filter')
  await assertGroupTitles('today', ['SMOKE：今天较早', 'SMOKE：今天较晚'])
  console.log('阶段 5/7：首页分组排序和课程筛选已通过。')

  await page.locator('[data-tab="coursework"]').click()
  await page.locator('#coursework-course-filter').selectOption({ label: '星图设计' })
  const managementCards = page.locator('#coursework-app [data-coursework]')
  assert.ok((await managementCards.allTextContents()).every(text => text.includes('星图设计')), 'management course filter should show only the selected course')
  await clearCourseFilter('#coursework-course-filter')

  const linkCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const submissionLink = linkCard.locator('[data-coursework-link]')
  assert.equal(await submissionLink.getAttribute('href'), 'https://example.edu/submit/coursework')
  const popupPromise = context.waitForEvent('page', { timeout: 10_000 })
  await submissionLink.click()
  const popup = await popupPromise
  await popup.waitForURL('https://example.edu/submit/coursework', { timeout: 10_000 })
  assert.equal(popup.url(), 'https://example.edu/submit/coursework', 'submission link should open its entered destination')
  await popup.close()

  const editable = await createCoursework('SMOKE：编辑前', '数据素养', await localDeadline(3, 11, 0))
  await editable.locator('[data-coursework-edit]').click()
  await form.locator('[name="title"]').fill('SMOKE：编辑后')
  await form.locator('[name="notes"]').fill('已在学生页面修改')
  await form.locator('button[type="submit"]').click()
  await page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：编辑后' }).waitFor({ state: 'visible' })
  assert.equal(await page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：编辑后' }).count(), 1, 'edited coursework should replace its prior title')

  const removable = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：待删除' })
  page.once('dialog', dialog => dialog.accept())
  await removable.locator('[data-coursework-delete]').click()
  await removable.waitFor({ state: 'detached' })
  console.log('阶段 6/7：提交链接、作业编辑与删除已通过。')

  const completionCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const completion = completionCard.locator('[data-coursework-complete]')
  const isCheckbox = await completion.evaluate(element => element instanceof HTMLInputElement && element.type === 'checkbox')
  if (isCheckbox) await completion.check()
  else await completion.click()
  await page.locator('#coursework-app [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' }).waitFor({ state: 'visible' })
  await page.reload()
  await page.locator('[data-tab="coursework"]').click()
  const completedCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await completedCard.waitFor({ state: 'visible' })
  const persistedCompletion = completedCard.locator('[data-coursework-complete]')
  if (isCheckbox) assert.equal(await persistedCompletion.isChecked(), true, 'completion should persist after reload')
  else assert.ok(/重新打开|撤销完成/.test(await persistedCompletion.innerText()), 'completed item should offer a reopen action')

  await stopApi()
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, 'restarted FastAPI')
  await page.reload()
  await page.locator('[data-tab="coursework"]').click()
  const afterRestart = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await afterRestart.waitFor({ state: 'visible' })
  const reopenedControl = afterRestart.locator('[data-coursework-complete]')
  if (isCheckbox) await reopenedControl.uncheck()
  else await reopenedControl.click()
  await page.locator('[data-tab="chat"]').click()
  await page.locator('#home-coursework-list [data-coursework-group="today"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' }).waitFor({ state: 'visible' })
  assert.ok((await page.locator('#home-coursework-list [data-coursework-group="today"]').innerText()).includes('SMOKE：今天较晚'), 'reopened assignment should return to its correct upcoming group')

  await page.locator('[data-tab="coursework"]').click()
  const overdueCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' })
  const overdueCompletion = overdueCard.locator('[data-coursework-complete]')
  await overdueCompletion.check()
  const completedOverdue = page.locator('#coursework-app [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' })
  await completedOverdue.waitFor({ state: 'visible' })
  await page.locator('[data-tab="chat"]').click()
  await assertGroupTitles('overdue', [])
  await page.locator('[data-tab="coursework"]').click()
  const completedOverdueInManager = page.locator('#coursework-app [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' })
  await completedOverdueInManager.locator('[data-coursework-complete]').uncheck()
  await page.locator('[data-tab="chat"]').click()
  await page.locator('#home-coursework-list [data-coursework-group="overdue"] [data-coursework]').filter({ hasText: 'SMOKE：逾期作业' }).waitFor({ state: 'visible' })
  await assertGroupTitles('overdue', ['SMOKE：逾期作业'])
  console.log('阶段 7/7：完成、刷新、后端重启、重新打开和逾期状态恢复已通过。')

  assert.deepEqual(pageErrors, [], 'student page should not raise browser errors')
  process.stdout.write('两门课程的截止分组、筛选、链接、编辑删除、完成及重启持久化均通过。\n')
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
