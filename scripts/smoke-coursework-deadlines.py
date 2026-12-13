#!/usr/bin/env python3
"""通过真实 API 和学生网页验证课程作业截止时间流程。"""

from __future__ import annotations

import os
import shutil
import signal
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

async function waitForUrl(url, process, description, timeout = 90_000) {
  const startedAt = Date.now()
  const deadline = startedAt + timeout
  while (Date.now() < deadline) {
    if (process.exitCode !== null) throw new Error(`${description} 尚未就绪就已停止。\n${apiOutput}${viteOutput}`)
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {}
    await delay(250)
  }
  throw new Error(`等待 ${description} 就绪超时（等待 ${Math.round((Date.now() - startedAt) / 1000)} 秒，PID ${process.pid}，退出码 ${process.exitCode}）。\n${apiOutput}${viteOutput}`)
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
  const notes = form.locator('[name="notes"]')
  try {
    await notes.fill(`冒烟验收：${title}`)
  } catch (error) {
    const state = await notes.evaluate(element => {
      const ancestors = []
      for (let current = element; current; current = current.parentElement) {
        const style = getComputedStyle(current)
        const rect = current.getBoundingClientRect()
        ancestors.push({
          tag: current.tagName,
          id: current.id,
          className: typeof current.className === 'string' ? current.className : '',
          hidden: current.hidden,
          disabled: 'disabled' in current ? current.disabled : undefined,
          display: style.display,
          visibility: style.visibility,
          opacity: style.opacity,
          rect: { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
        })
        if (ancestors.length === 8) break
      }
      return {
        value: element.value,
        disabled: element.disabled,
        readOnly: element.readOnly,
        checkVisibility: element.checkVisibility(),
        ancestors,
        activeElement: document.activeElement?.outerHTML?.slice(0, 300),
      }
    })
    console.error(`备注输入框状态（${title}）：`, JSON.stringify(state))
    throw error
  }
  if (submitUrl) await form.locator('[name="submit_url"]').fill(submitUrl)
  const saveResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/coursework',
    { timeout: 45_000 },
  )
  const [, saveResponse] = await Promise.all([
    form.locator('button[type="submit"]').click(),
    saveResponsePromise,
  ])
  if (!saveResponse.ok()) {
    const problem = await saveResponse.json().catch(() => null)
    throw new Error(`保存作业“${title}”失败（HTTP ${saveResponse.status()}）${problem?.detail ? `：${problem.detail}` : ''}`)
  }
  const card = page.locator('#coursework-app [data-coursework]').filter({ hasText: title })
  try {
    await card.waitFor({ state: 'visible', timeout: 45_000 })
  } catch (error) {
    const feedback = await page.locator('#coursework-app [data-coursework-feedback]').innerText().catch(() => '')
    throw new Error(`作业“${title}”已保存，但 45 秒内未显示在管理列表中。页面反馈：${feedback}\n${error.message}`)
  }
  return card
}

async function assertGroupTitles(group, expected) {
  const cards = page.locator(`#home-coursework-list [data-coursework-group="${group}"] [data-coursework]`)
  const titles = await cards.evaluateAll(elements => elements.map(element => element.querySelector('[data-coursework-title], h3, h4')?.textContent?.trim() ?? element.textContent?.trim() ?? ''))
  assert.deepEqual(titles, expected, `首页 ${group} 分组中的作业应按截止时间排序`)
}

async function assertFocusTitles(section, expected) {
  const cards = page.locator(`#assignment-focus-${section} [data-assignment-focus-item]`)
  const titles = await cards.evaluateAll(elements => elements.map(element => element.querySelector('strong, label span')?.textContent?.trim() ?? ''))
  assert.deepEqual(titles, expected, `首页${section === 'recent' ? '近期作业' : '今天完成清单'}应按截止时间排序`)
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
  await waitForUrl(`${apiUrl}/api/health`, api, 'FastAPI', 120_000)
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

  const launchOptions = { headless: true }
  if (process.env.SMOKE_CHROMIUM_EXECUTABLE) {
    launchOptions.executablePath = process.env.SMOKE_CHROMIUM_EXECUTABLE
  }
  browser = await chromium.launch(launchOptions)
  context = await browser.newContext({ timezoneId: browserTimezone })
  await context.route('https://example.edu/**', route => route.fulfill({
    status: 200,
    contentType: 'text/html; charset=utf-8',
    body: '<!doctype html><html lang="zh-CN"><title>作业提交入口</title><p>提交链接已打开。</p></html>',
  }))
  page = await context.newPage()
  page.setDefaultTimeout(30_000)
  page.setDefaultNavigationTimeout(30_000)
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
  const homeCalendarCoursework = page.locator('#home-coursework-list [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const homeCalendarDeadline = (await homeCalendarCoursework.locator('.coursework-deadline').innerText()).trim()
  await homeCalendarCoursework.locator('[data-coursework-home-detail]').click()
  const homeDetails = homeCalendarCoursework.locator('[data-coursework-home-details]')
  await homeDetails.waitFor({ state: 'visible' })
  assert.ok((await homeDetails.innerText()).includes('冒烟验收：SMOKE：今天较晚'), '首页作业详情应显示作业说明')
  assert.equal(await homeDetails.locator('[data-coursework-link]').getAttribute('href'), 'https://example.edu/submit/coursework', '首页作业详情应显示提交入口')
  await page.locator('[data-tab="class-calendar"]').click()
  const calendarCoursework = page.locator('#ct-personal-coursework [data-calendar-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await calendarCoursework.waitFor({ state: 'visible' })
  assert.equal(await calendarCoursework.getAttribute('data-coursework-title'), 'SMOKE：今天较晚', '个人日历应显示与首页相同的作业标题')
  assert.equal((await calendarCoursework.locator('[data-coursework-deadline]').innerText()).trim(), homeCalendarDeadline, '个人日历的截止时间应与首页显示一致')
  const courseCardCoursework = course => page.locator(`[data-ct-course-name="${course}"] [data-calendar-coursework]`)
  const starCoursework = await courseCardCoursework('星图设计').evaluateAll(items => items.map(item => item.getAttribute('data-coursework-title')))
  const dataCoursework = await courseCardCoursework('数据素养').evaluateAll(items => items.map(item => item.getAttribute('data-coursework-title')))
  assert.deepEqual(starCoursework, ['SMOKE：逾期作业', 'SMOKE：今天较晚', 'SMOKE：待删除'], '星图设计课程卡应按截止顺序只显示本课程的近期待办')
  assert.deepEqual(dataCoursework, ['SMOKE：另一门逾期', 'SMOKE：今天较早', 'SMOKE：七天后'], '数据素养课程卡应按截止顺序只显示本课程的近期待办')
  const courseCardToday = courseCardCoursework('星图设计').filter({ hasText: 'SMOKE：今天较晚' })
  assert.equal((await courseCardToday.locator('[data-coursework-deadline]').innerText()).trim(), homeCalendarDeadline, '课程卡截止时间应与首页显示一致')
  await calendarCoursework.locator('[data-coursework-detail]').click()
  const calendarDetails = calendarCoursework.locator('[data-coursework-details]')
  await calendarDetails.waitFor({ state: 'visible' })
  const detailsText = await calendarDetails.innerText()
  assert.ok(detailsText.includes('星图设计'), '个人日历作业详情应显示所属课程')
  assert.ok(detailsText.includes('冒烟验收：SMOKE：今天较晚'), '个人日历作业详情应显示作业说明')
  assert.ok(detailsText.includes('未完成'), '个人日历作业详情应显示完成状态')
  await page.locator('[data-tab="chat"]').click()
  console.log('阶段 5/8：首页分组与筛选、个人日历作业标题和截止时间一致性及详情已通过。')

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
  const removableId = await removable.getAttribute('data-coursework')
  assert.ok(removableId, '待删除作业应包含后端记录 ID')
  const deleteResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'DELETE' && new URL(response.url()).pathname === `/api/coursework/${removableId}`,
    { timeout: 45_000 },
  )
  const [, deleteResponse] = await Promise.all([
    removable.locator('[data-coursework-delete]').click(),
    deleteResponsePromise,
  ])
  if (!deleteResponse.ok()) {
    const problem = await deleteResponse.json().catch(() => null)
    throw new Error(`删除作业“SMOKE：待删除”失败（HTTP ${deleteResponse.status()}）${problem?.detail ? `：${problem.detail}` : ''}`)
  }
  try {
    await removable.waitFor({ state: 'detached', timeout: 45_000 })
  } catch (error) {
    const feedback = await page.locator('#coursework-app [data-coursework-feedback]').innerText().catch(() => '')
    throw new Error(`删除请求成功，但待删除作业卡片 45 秒内未从列表移除。页面反馈：${feedback}\n${error.message}`)
  }
  console.log('阶段 6/8：提交链接、作业编辑与删除已通过。')

  await page.locator('[data-tab="chat"]').click()
  console.log('阶段 7.1/8：返回首页，准备切换作业完成状态。')
  const completionCard = page.locator('#home-coursework-list [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const completion = completionCard.locator('[data-coursework-complete]')
  const completionId = await completion.getAttribute('data-coursework-complete')
  assert.ok(completionId, '首页作业完成控件应包含后端记录 ID')
  const completionResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'PATCH' && new URL(response.url()).pathname === `/api/coursework/${completionId}/completion`,
    { timeout: 15_000 },
  )
  const [, completionResponse] = await Promise.all([completion.check(), completionResponsePromise])
  assert.ok(completionResponse.ok(), `标记首页作业完成应成功，实际 HTTP ${completionResponse.status()}`)
  const homeCompletedCard = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await homeCompletedCard.waitFor({ state: 'visible' })
  await assertGroupTitles('today', ['SMOKE：今天较早'])
  console.log('阶段 7.2/8：首次首页完成状态更新通过，准备验证刷新。')
  await page.reload()
  await page.locator('[data-tab="chat"]').click()
  const completedAfterReload = page.locator('#home-coursework-list [data-coursework-group="completed"] [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await completedAfterReload.waitFor({ state: 'visible' })
  assert.equal(await completedAfterReload.locator('[data-coursework-complete]').isChecked(), true, '刷新后首页应保留作业完成状态')

  console.log('阶段 7.3/8：刷新后状态保留通过，准备重启 FastAPI。')
  await stopApi()
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, '重启后的 FastAPI', 120_000)
  console.log('阶段 7.4/8：FastAPI 重启并恢复就绪。')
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
  console.log('阶段 7.5/8：重启后编辑/删除/完成数据均从后端恢复，准备验证重新打开与逾期状态。')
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

  await assertFocusTitles('recent', [
    'SMOKE：逾期作业', 'SMOKE：另一门逾期', 'SMOKE：今天较早', 'SMOKE：今天较晚', 'SMOKE：编辑后', 'SMOKE：七天后',
  ])
  const focusOverdueRecent = page.locator('#assignment-focus-recent [data-assignment-focus-item]').filter({ hasText: 'SMOKE：逾期作业' })
  const focusTodayRecent = page.locator('#assignment-focus-recent [data-assignment-focus-item]').filter({ hasText: 'SMOKE：今天较晚' })
  const focusOverdueId = await focusOverdueRecent.getAttribute('data-assignment-focus-item')
  const focusTodayId = await focusTodayRecent.getAttribute('data-assignment-focus-item')
  assert.ok(focusOverdueId && focusTodayId, '近期清单应提供真实课程作业记录')
  assert.ok((await focusOverdueRecent.innerText()).includes('星图设计'), '近期作业应显示所属课程')
  assert.ok((await focusTodayRecent.innerText()).includes('星图设计'), '另一项近期作业应显示所属课程')

  const addOverdueResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === `/api/assignment-focus/${focusOverdueId}`,
    { timeout: 10_000 },
  )
  const [, addOverdueResponse] = await Promise.all([focusOverdueRecent.locator('[data-assignment-focus-add]').click(), addOverdueResponsePromise])
  assert.ok(addOverdueResponse.ok(), `加入逾期作业应成功，实际 HTTP ${addOverdueResponse.status()}`)
  await page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"]`).waitFor({ state: 'visible' })
  await focusOverdueRecent.waitFor({ state: 'detached' })

  const cancelOverdueResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'DELETE' && new URL(response.url()).pathname === `/api/assignment-focus/${focusOverdueId}`,
    { timeout: 10_000 },
  )
  const focusOverdueToday = page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"]`)
  const [, cancelOverdueResponse] = await Promise.all([focusOverdueToday.locator('[data-assignment-focus-remove]').click(), cancelOverdueResponsePromise])
  assert.ok(cancelOverdueResponse.ok(), `取消今日安排应成功，实际 HTTP ${cancelOverdueResponse.status()}`)
  await page.locator(`#assignment-focus-recent [data-assignment-focus-item="${focusOverdueId}"]`).waitFor({ state: 'visible' })
  await focusOverdueToday.waitFor({ state: 'detached' })

  const addTodayResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === `/api/assignment-focus/${focusTodayId}`,
    { timeout: 10_000 },
  )
  const focusTodayRecentAfterCancel = page.locator(`#assignment-focus-recent [data-assignment-focus-item="${focusTodayId}"]`)
  const [, addTodayResponse] = await Promise.all([focusTodayRecentAfterCancel.locator('[data-assignment-focus-add]').click(), addTodayResponsePromise])
  assert.ok(addTodayResponse.ok(), `加入今日作业应成功，实际 HTTP ${addTodayResponse.status()}`)
  await page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusTodayId}"]`).waitFor({ state: 'visible' })

  const addOverdueAgainResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === `/api/assignment-focus/${focusOverdueId}`,
    { timeout: 10_000 },
  )
  const focusOverdueRecentAgain = page.locator(`#assignment-focus-recent [data-assignment-focus-item="${focusOverdueId}"]`)
  const [, addOverdueAgainResponse] = await Promise.all([focusOverdueRecentAgain.locator('[data-assignment-focus-add]').click(), addOverdueAgainResponsePromise])
  assert.ok(addOverdueAgainResponse.ok(), `重新加入逾期作业应成功，实际 HTTP ${addOverdueAgainResponse.status()}`)
  await page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"]`).waitFor({ state: 'visible' })
  await assertFocusTitles('today', ['SMOKE：逾期作业', 'SMOKE：今天较晚'])

  const completeFocusResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'PATCH' && new URL(response.url()).pathname === `/api/assignment-focus/${focusOverdueId}/completion`,
    { timeout: 10_000 },
  )
  const focusCompletion = page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"] [data-assignment-focus-complete]`)
  const [, completeFocusResponse] = await Promise.all([focusCompletion.check(), completeFocusResponsePromise])
  assert.ok(completeFocusResponse.ok(), `完成今日作业应成功，实际 HTTP ${completeFocusResponse.status()}`)
  await page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"] [data-assignment-focus-complete]:checked`).waitFor({ state: 'visible' })
  assert.equal(await page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusTodayId}"] [data-assignment-focus-complete]`).isChecked(), false, '另一项今日作业应保持未完成')
  await assertFocusTitles('today', ['SMOKE：逾期作业', 'SMOKE：今天较晚'])
  console.log('阶段 8/9：首页真实近期作业排序、两项跨日期清单、取消重加与完成状态已通过，准备重启验证个人清单持久化。')

  await stopApi()
  startApi()
  await waitForUrl(`${apiUrl}/api/health`, api, '重启后的 FastAPI（今日清单）', 120_000)
  await page.reload()
  await page.locator('[data-tab="chat"]').click()
  const overdueFocusAfterRestart = page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusOverdueId}"]`)
  const todayFocusAfterRestart = page.locator(`#assignment-focus-today [data-assignment-focus-item="${focusTodayId}"]`)
  await overdueFocusAfterRestart.waitFor({ state: 'visible' })
  await todayFocusAfterRestart.waitFor({ state: 'visible' })
  assert.equal(await overdueFocusAfterRestart.locator('[data-assignment-focus-complete]').isChecked(), true, '重启后应保留今日清单中的已完成状态')
  assert.equal(await todayFocusAfterRestart.locator('[data-assignment-focus-complete]').isChecked(), false, '重启后应保留另一项未完成状态')
  await assertFocusTitles('today', ['SMOKE：逾期作业', 'SMOKE：今天较晚'])
  console.log('阶段 8.2/9：重启 FastAPI 后今日清单仍保留一项已完成和一项未完成作业。')

  console.log('阶段 9/9：准备按课程下载日历并核对 ICS 内容。')
  await setCourseFilter('#home-course-filter', '数据素养')
  const exportResponsePromise = page.waitForResponse(response => {
    const responseUrl = new URL(response.url())
    return responseUrl.pathname === '/api/coursework/export' && response.request().method() === 'GET'
  }, { timeout: 10_000 }).catch(async error => {
    const feedbackText = await page.locator('#home-coursework [data-coursework-feedback]').innerText()
    throw new Error(`首页日历导出没有请求课程作业导出 API（页面反馈：${feedbackText || '无'}）。${error.message}`)
  })
  const downloadPromise = page.waitForEvent('download', { timeout: 10_000 }).catch(async error => {
    const feedbackText = await page.locator('#home-coursework [data-coursework-feedback]').innerText()
    const visible = await page.locator('#home-coursework [data-export-coursework]').isVisible()
    throw new Error(`首页日历导出未触发下载（按钮可见：${visible}；页面反馈：${feedbackText || '无'}）。${error.message}`)
  })
  await page.locator('#home-coursework [data-export-coursework]').click()
  const [exportResponse, download] = await Promise.all([exportResponsePromise, downloadPromise])
  assert.ok(exportResponse.ok(), `课程作业导出 API 应成功返回，实际 HTTP ${exportResponse.status()}`)
  const exportUrl = new URL(exportResponse.url())
  assert.equal(exportUrl.searchParams.get('student_id'), 'demo-001', '导出 API 应按当前学生读取个人作业')
  assert.equal(exportUrl.searchParams.get('course'), '数据素养', '导出 API 应使用首页所选课程')
  assert.equal(exportUrl.searchParams.get('include_completed') ?? 'false', 'false', '默认不应导出已完成作业')
  assert.equal(exportUrl.searchParams.get('reminder_minutes') ?? '60', '60', '导出日历应包含默认的一小时前提醒')
  assert.match(exportResponse.headers()['content-type'] ?? '', /^text\/calendar(?:;|$)/i, '导出 API 应返回日历 MIME 类型')
  assert.match(exportResponse.headers()['content-disposition'] ?? '', /filename="coursework-deadlines\.ics"/i, '导出 API 应提供 ICS 文件名')
  assert.equal(download.suggestedFilename(), 'coursework-deadlines.ics', '首页应下载 ICS 日历文件')
  const [calendar, downloadedCalendar] = await Promise.all([
    exportResponse.text(), readFile(await download.path(), 'utf8'),
  ])
  const normalizeCalendarTimestamp = value => value.replace(/^DTSTAMP:\d{8}T\d{6}Z$/gm, 'DTSTAMP:<timestamp>')
  assert.equal(normalizeCalendarTimestamp(downloadedCalendar), normalizeCalendarTimestamp(calendar), '浏览器下载内容除请求生成时间外应与导出 API 返回的日历完全一致')
  assert.ok(calendar.startsWith('BEGIN:VCALENDAR\r\n'), 'API 应返回 CRLF 分隔的 iCalendar 内容')
  assert.ok(calendar.endsWith('END:VCALENDAR\r\n'), 'API 返回的日历应正常闭合')
  const events = calendar.split('BEGIN:VEVENT\r\n').slice(1).map(event => event.split('\r\nEND:VEVENT')[0])
  assert.equal(events.length, 4, '选择数据素养后应只导出该课程的四项保留作业')
  assert.ok(!calendar.includes('星图设计'), '导出的数据素养日历不应包含其他课程')
  assert.equal((calendar.match(/BEGIN:VALARM\r\n/g) ?? []).length, 4, '每项作业都应有一个日历提醒')
  assert.equal((calendar.match(/TRIGGER:-PT60M\r\n/g) ?? []).length, 4, '每项作业都应提前一小时提醒')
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
  console.log('阶段 9/9：后端重启后，浏览器通过导出 API 按课程下载 ICS；返回内容、提醒、事件标题、课程描述、截止时间及 UTC 时区转换均通过。')
  await clearCourseFilter('#home-course-filter')

  await page.locator('[data-tab="coursework"]').click()
  const dueFrom = page.locator('#coursework-due-from')
  const dueTo = page.locator('#coursework-due-to')
  const today = todaySecondAt.slice(0, 10)
  await dueFrom.fill(today)
  await dueTo.fill(today)
  const dueDateCards = page.locator('#coursework-app [data-coursework]')
  await page.waitForFunction(() => document.querySelectorAll('#coursework-app [data-coursework]').length === 2)
  assert.deepEqual(
    await dueDateCards.evaluateAll(elements => elements.map(element => element.getAttribute('data-coursework-title'))),
    ['SMOKE：今天较早', 'SMOKE：今天较晚'],
    '起止日期设为今天后，看板应只显示当天两项作业并排除未来作业',
  )
  await dueFrom.fill('')
  await dueTo.fill('')

  const progressCard = page.locator('#coursework-app [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  const progressId = await progressCard.getAttribute('data-coursework')
  assert.ok(progressId, '待拆解作业应包含后端记录 ID')
  await progressCard.locator('[data-coursework-edit]').click()
  await form.locator('[name="steps"]').fill('拆解任务：整理资料')
  const initialStepResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'PATCH' && new URL(response.url()).pathname === `/api/coursework/${progressId}`,
    { timeout: 15_000 },
  )
  const [, initialStepResponse] = await Promise.all([form.locator('button[type="submit"]').click(), initialStepResponsePromise])
  assert.ok(initialStepResponse.ok(), `保存初始作业步骤应成功，实际 HTTP ${initialStepResponse.status()}`)

  const addStep = async (text) => {
    const form = progressCard.locator('form[data-coursework-add-step]')
    await form.locator('[name="step"]').fill(text)
    const responsePromise = page.waitForResponse(response =>
      response.request().method() === 'PATCH' && new URL(response.url()).pathname === `/api/coursework/${progressId}`,
      { timeout: 15_000 },
    )
    const [, response] = await Promise.all([form.locator('button[type="submit"]').click(), responsePromise])
    assert.ok(response.ok(), `添加作业步骤应成功，实际 HTTP ${response.status()}`)
  }
  await addStep('拆解任务：完成检查')
  const progress = progressCard.locator('[data-coursework-progress]')
  await progress.locator('input[data-coursework-step]').first().check()
  await page.waitForFunction(id => {
    const progress = document.querySelector(`[data-coursework-progress="${CSS.escape(id)}"]`)
    return progress?.querySelector('progress')?.value === 50
  }, progressId)
  assert.ok((await progress.innerText()).includes('完成进度 50%'), '完成两步中的一步后看板应显示 50% 进度')
  assert.equal(await progress.locator('input[data-coursework-step]').nth(0).isChecked(), true, '第一步应记录为已完成')
  assert.equal(await progress.locator('input[data-coursework-step]').nth(1).isChecked(), false, '第二步应保持未完成')

  await page.locator('[data-tab="chat"]').click()
  const homeProgressCard = page.locator('#home-coursework-list [data-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await homeProgressCard.locator('[data-coursework-progress] progress[value="50"]').waitFor({ state: 'visible' })
  assert.equal(await homeProgressCard.locator('[data-coursework-progress] [data-step-id]').nth(0).getAttribute('class'), 'is-completed', '首页应同步显示已完成步骤')
  assert.equal(await homeProgressCard.locator('[data-coursework-progress] [data-step-id]').nth(1).getAttribute('class'), '', '首页应同步显示未完成步骤')
  await page.locator('[data-tab="class-calendar"]').click()
  const detailProgressCard = page.locator('#ct-personal-coursework [data-calendar-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await detailProgressCard.waitFor({ state: 'visible' })
  await detailProgressCard.locator('[data-coursework-detail]').click()
  const detailProgress = detailProgressCard.locator('[data-coursework-details] [data-coursework-progress]')
  await detailProgress.locator('progress[value="50"]').waitFor({ state: 'visible' })
  assert.equal(await detailProgress.locator('[data-step-id]').nth(0).getAttribute('class'), 'is-completed', '课程详情应同步显示已完成步骤')
  assert.equal(await detailProgress.locator('[data-step-id]').nth(1).getAttribute('class'), '', '课程详情应同步显示未完成步骤')
  assert.ok((await detailProgressCard.innerText()).includes('SMOKE：今天较晚'), '课程详情应显示与首页相同的近期未完成作业')
  const courseProgressCard = page.locator('[data-ct-course-name="星图设计"] [data-calendar-coursework]').filter({ hasText: 'SMOKE：今天较晚' })
  await courseProgressCard.locator('[data-coursework-detail]').click()
  const courseProgress = courseProgressCard.locator('[data-coursework-details] [data-coursework-progress]')
  await courseProgress.locator('progress[value="50"]').waitFor({ state: 'visible' })
  assert.equal(await courseProgress.locator('[data-step-id]').nth(0).getAttribute('class'), 'is-completed', '课程卡应同步显示已完成步骤')
  assert.equal(await courseProgress.locator('[data-step-id]').nth(1).getAttribute('class'), '', '课程卡应同步显示未完成步骤')
  console.log('作业看板验收：按截止日期筛选当天作业、添加和勾选步骤，并确认 50% 进度同步显示在首页与课程详情。')

  assert.deepEqual(pageErrors, [], '学生页面不应出现浏览器错误')
  process.stdout.write('两门课程的截止分组、日期筛选、作业步骤进度、首页与课程详情同步、今日学习清单、链接、编辑删除、完成重开、重启持久化及 ICS 导出均通过。\n')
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
    with tempfile.TemporaryDirectory(prefix="coursework-deadlines-smoke-") as data_directory:
        browser_store = Path(environment.get("PLAYWRIGHT_BROWSERS_PATH", WEB / ".playwright-cache"))
        command_environment = {
            **environment,
            "SMOKE_ROOT": str(ROOT),
            "SMOKE_WEB": str(WEB),
            "SMOKE_PYTHON": sys.executable,
            "TMPDIR": data_directory,
            "PLAYWRIGHT_BROWSERS_PATH": str(browser_store),
        }
        chromium_executable = environment.get("SMOKE_CHROMIUM_EXECUTABLE")
        has_browser = chromium_executable and Path(chromium_executable).is_file()
        has_browser = has_browser or any(browser_store.glob("chromium-*/chrome-linux/chrome"))
        has_browser = has_browser or any(browser_store.glob("chromium-*/chrome-linux64/chrome"))
        has_browser = has_browser or any(browser_store.glob("chromium_headless_shell-*/chrome-linux/headless_shell"))
        if not has_browser:
            try:
                subprocess.run(
                    ["npx", "playwright", "install", "chromium", "--only-shell"],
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
        process = subprocess.Popen(
            command, cwd=WEB, env=command_environment, start_new_session=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        try:
            output, _ = process.communicate(timeout=360)
            if output:
                print(output, end="" if output.endswith("\n") else "\n")
            return_code = process.returncode
            if return_code:
                print(f"课程作业真实应用冒烟验证失败，退出码 {return_code}。", file=sys.stderr)
                return return_code
            print("课程作业真实应用冒烟验证通过。")
            return 0
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                output, _ = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                output, _ = process.communicate()
            if output:
                print(output, end="" if output.endswith("\n") else "\n")
            print("课程作业真实应用冒烟验证超时，已停止本次启动的服务进程。", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
