// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const sampleCsv = readFileSync(resolve(process.cwd(), '../smart_campus_assistant/timetable_planner/sample_timetable.csv'), 'utf8')

vi.hoisted(() => {
  document.body.innerHTML = '<div id="app"></div>'
})

import './main'

describe('planner app flow', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('imports the sample, adds a 90-minute suggestion and downloads a week calendar', async () => {
    const upload = new File([sampleCsv], 'sample_timetable.csv', { type: 'text/csv' })
    Object.defineProperty(upload, 'text', { value: vi.fn(async () => sampleCsv) })
    const BrowserFormData = window.FormData
    vi.stubGlobal('FormData', class extends BrowserFormData {
      constructor(form?: HTMLFormElement) {
        super(form)
        if (form?.id === 'planner-import') this.set('timetable', upload)
      }
    })
    const downloaded: Blob[] = []
    vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
      downloaded.push(blob as Blob)
      return 'blob:calendar-export'
    })
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    const clickDownload = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toMatch(/^study-plan-\d{4}-\d{2}-\d{2}\.ics$/)
    })
    document.querySelector<HTMLButtonElement>('[data-tab="planner"]')!.click()

    const importComplete = new Promise<void>((resolve) => {
      const status = document.querySelector<HTMLElement>('#planner-status')!
      const observer = new MutationObserver(() => {
        if (!status.textContent?.includes('已导入 10 节每周课程')) return
        observer.disconnect()
        resolve()
      })
      observer.observe(status, { childList: true, subtree: true, characterData: true })
    })
    document.querySelector<HTMLFormElement>('#planner-import')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await importComplete
    expect(document.querySelectorAll('#class-list tr[data-class]')).toHaveLength(10)
    expect(document.querySelectorAll('#week-calendar .week-event.class')).toHaveLength(10)
    const correction = document.querySelector<HTMLInputElement>('#class-list [data-field="course"]')!
    correction.value = 'Corrected Calculus I'
    correction.dispatchEvent(new Event('change', { bubbles: true }))
    expect(document.querySelector('#week-calendar')?.textContent).toContain('Corrected Calculus I')

    document.querySelector<HTMLFormElement>('#study-search')!.requestSubmit()
    expect(document.querySelector('#study-suggestions')?.textContent).toContain('90 分钟')
    expect(document.querySelectorAll('#study-suggestions [data-add-suggestion]').length).toBeGreaterThan(0)
    const suggestion = document.querySelector<HTMLButtonElement>('#study-suggestions [data-add-suggestion="0"]')!
    suggestion.click()
    expect(document.querySelectorAll('#week-calendar .week-event.study')).toHaveLength(1)

    document.querySelector<HTMLButtonElement>('#export-calendar')!.click()
    expect(downloaded).toHaveLength(1)
    expect(downloaded[0].type).toBe('text/calendar;charset=utf-8')
    expect(downloaded[0].size).toBeGreaterThan(0)
    expect(clickDownload).toHaveBeenCalledOnce()
  })

  it('previews, edits, cancels and saves selected plans in the next week', async () => {
    const sourcePlans = [
      {
        id: 11,
        student_id: 'demo-001',
        task: '算法题',
        date: '2026-12-15',
        start: '09:00',
        end: '10:00',
      },
      {
        id: 12,
        student_id: 'demo-001',
        task: '阅读',
        date: '2026-12-17',
        start: '14:00',
        end: '15:30',
      },
    ]
    const requests: { url: string; init?: RequestInit }[] = []
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      requests.push({ url, init })
      const parsed = new URL(url)
      const method = init?.method ?? 'GET'
      let body: unknown = { items: [], days: [] }
      if (parsed.pathname === '/api/study-gap-plans' && method === 'GET') {
        body = parsed.searchParams.get('start_date') === '2026-12-21'
          ? { items: [], days: [] }
          : { items: sourcePlans, days: [] }
      } else if (parsed.pathname === '/api/study-gap-plans' && method === 'POST') {
        body = { item: { id: 13, ...JSON.parse(String(init?.body)) }, conflicts: [] }
      } else if (parsed.pathname === '/api/assignment-focus') {
        body = { recent_items: [], today_items: [] }
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.resetModules()
    document.body.innerHTML = '<div id="app"></div>'
    window.location.hash = '#api_base=http%3A%2F%2Fplanner.test'
    await import('./main')

    const weekStart = document.querySelector<HTMLInputElement>('#week-start')!
    weekStart.value = '2026-12-14'
    weekStart.dispatchEvent(new Event('change', { bubbles: true }))
    document.querySelector<HTMLButtonElement>('[data-tab="planner"]')!.click()
    await vi.waitFor(() => expect(fetchMock.mock.calls.some(([input]) => {
      const url = new URL(String(input))
      return url.pathname === '/api/study-gap-plans'
        && url.searchParams.get('start_date') === '2026-12-14'
        && url.searchParams.get('end_date') === '2026-12-20'
    })).toBe(true))

    document.querySelector<HTMLButtonElement>('#study-gap-copy-open')!.click()
    await vi.waitFor(() => expect(document.querySelectorAll('[data-copy-plan]')).toHaveLength(2))
    expect(document.querySelector<HTMLElement>('#study-gap-copy-preview')?.hidden).toBe(false)
    expect(document.querySelector('#study-gap-copy-summary')?.textContent).toContain('源周 2026-12-14 至 2026-12-20')
    expect(document.querySelector('#study-gap-copy-summary')?.textContent).toContain('目标周 2026-12-21 至 2026-12-27')
    expect(Array.from(document.querySelectorAll<HTMLInputElement>('[data-copy-date]')).map((field) => field.value))
      .toEqual(['2026-12-22', '2026-12-24'])

    const firstRow = document.querySelector<HTMLElement>('[data-copy-plan="11"]')!
    const secondRow = document.querySelector<HTMLElement>('[data-copy-plan="12"]')!
    secondRow.querySelector<HTMLInputElement>('[data-copy-select]')!.checked = false
    document.querySelector<HTMLButtonElement>('#study-gap-copy-cancel')!.click()
    expect(document.querySelector<HTMLElement>('#study-gap-copy-preview')?.hidden).toBe(true)
    expect(requests.filter(({ url, init }) => new URL(url).pathname === '/api/study-gap-plans' && (init?.method ?? 'GET') === 'POST'))
      .toHaveLength(0)

    document.querySelector<HTMLButtonElement>('#study-gap-copy-open')!.click()
    await vi.waitFor(() => expect(document.querySelectorAll('[data-copy-plan]')).toHaveLength(2))
    document.querySelector<HTMLElement>('[data-copy-plan="12"]')!
      .querySelector<HTMLInputElement>('[data-copy-select]')!.checked = false
    const editableRow = document.querySelector<HTMLElement>('[data-copy-plan="11"]')!
    const task = editableRow.querySelector<HTMLInputElement>('[data-copy-task]')!
    const date = editableRow.querySelector<HTMLInputElement>('[data-copy-date]')!
    const start = editableRow.querySelector<HTMLInputElement>('[data-copy-start]')!
    const end = editableRow.querySelector<HTMLInputElement>('[data-copy-end]')!
    task.value = '修改后的算法题'
    date.value = '2026-12-23'
    start.value = '10:15'
    end.value = '11:45'
    for (const field of [task, date, start, end]) field.dispatchEvent(new Event('change', { bubbles: true }))

    document.querySelector<HTMLButtonElement>('#study-gap-copy-save')!.click()
    await vi.waitFor(() => expect(document.querySelector<HTMLElement>('#study-gap-copy-preview')?.hidden).toBe(true))

    const studyGapPosts = requests.filter(({ url, init }) => {
      return new URL(url).pathname === '/api/study-gap-plans' && init?.method === 'POST'
    })
    expect(studyGapPosts).toHaveLength(1)
    expect(JSON.parse(String(studyGapPosts[0].init?.body))).toEqual({
      student_id: 'demo-001',
      task: '修改后的算法题',
      date: '2026-12-23',
      start: '10:15',
      end: '11:45',
    })
  })
})
