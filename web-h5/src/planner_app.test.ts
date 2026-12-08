// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const waitFor = async (condition: () => boolean) => {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (condition()) return
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
  throw new Error(`Timed out waiting for the planner UI. ${document.querySelector('#planner-status')?.textContent}`)
}

describe('planner app flow', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    delete (File.prototype as unknown as { text?: () => Promise<string> }).text
    vi.resetModules()
    localStorage.clear()
  })

  it('imports the sample, adds a 90-minute suggestion and downloads a week calendar', async () => {
    document.body.innerHTML = '<div id="app"></div>'
    const csv = await readFile(resolve(process.cwd(), '../smart_campus_assistant/timetable_planner/sample_timetable.csv'), 'utf8')
    Object.defineProperty(File.prototype, 'text', { value: vi.fn(async () => csv), configurable: true })
    const upload = new File([csv], 'sample_timetable.csv', { type: 'text/csv' })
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
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toMatch(/^study-plan-\d{4}-\d{2}-\d{2}\.ics$/)
    })
    await import('./main')

    document.querySelector<HTMLButtonElement>('[data-tab="planner"]')!.click()
    document.querySelector<HTMLFormElement>('#planner-import')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await waitFor(() => document.querySelectorAll('#class-list tr[data-class]').length === 10)
    expect(document.querySelectorAll('#week-calendar .week-event.class')).toHaveLength(10)
    const correction = document.querySelector<HTMLInputElement>('#class-list [data-field="course"]')!
    correction.value = 'Corrected Calculus I'
    correction.dispatchEvent(new Event('change', { bubbles: true }))
    expect(document.querySelector('#week-calendar')?.textContent).toContain('Corrected Calculus I')

    document.querySelector<HTMLFormElement>('#study-search')!.requestSubmit()
    await waitFor(() => document.querySelectorAll('#study-suggestions [data-add-suggestion]').length > 0)
    const suggestion = document.querySelector<HTMLButtonElement>('#study-suggestions [data-add-suggestion="0"]')!
    suggestion.click()
    expect(document.querySelectorAll('#week-calendar .week-event.study')).toHaveLength(1)

    document.querySelector<HTMLButtonElement>('#export-calendar')!.click()
    expect(downloaded).toHaveLength(1)
    const calendar = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = () => reject(reader.error)
      reader.readAsText(downloaded[0])
    })
    expect(calendar).toContain('BEGIN:VCALENDAR')
    expect(calendar.match(/BEGIN:VEVENT/g)).toHaveLength(11)
    expect(calendar).toContain('SUMMARY:自习')
    expect(calendar).toContain('DTSTART:')
  }, 30000)
})
