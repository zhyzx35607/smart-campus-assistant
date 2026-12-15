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
  }, 20_000)
})
