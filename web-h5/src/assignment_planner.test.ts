// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const waitFor = async (condition: () => boolean) => {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (condition()) return
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
  throw new Error(`Timed out waiting for assignments. ${document.querySelector('#assignment-status')?.textContent}`)
}

const localToday = () => {
  const date = new Date()
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 10)
}

const nextDay = (date: string) => {
  const next = new Date(`${date}T12:00:00Z`)
  next.setUTCDate(next.getUTCDate() + 1)
  return next.toISOString().slice(0, 10)
}

describe('assignment planner app flow', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    delete (File.prototype as unknown as { text?: () => Promise<string> }).text
    vi.resetModules()
    localStorage.clear()
  })

  it('imports coursework, adds an assignment, plans within budget, tracks completion, and exports', async () => {
    document.body.innerHTML = '<div id="app"></div>'
    const sample = await readFile(resolve(process.cwd(), '../examples/assignments/coursework.csv'), 'utf8')
    const today = localToday()
    const csv = `${sample.trimEnd()}\nDeadline crunch,${nextDay(today)},10000,0\n`
    Object.defineProperty(File.prototype, 'text', { value: vi.fn(async () => csv), configurable: true })
    const upload = new File([csv], 'coursework.csv', { type: 'text/csv' })
    const BrowserFormData = window.FormData
    vi.stubGlobal('FormData', class extends BrowserFormData {
      constructor(form?: HTMLFormElement) {
        super(form)
        if (form?.id === 'assignment-import') this.set('assignments', upload)
      }
    })

    const downloads: Blob[] = []
    vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
      downloads.push(blob as Blob)
      return 'blob:assignment-calendar'
    })
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined)

    await import('./main')
    document.querySelector<HTMLButtonElement>('[data-tab="assignments"]')!.click()
    document.querySelector<HTMLFormElement>('#assignment-import')!.dispatchEvent(
      new Event('submit', { bubbles: true, cancelable: true }),
    )
    const sampleRows = sample.trim().split(/\r?\n/).slice(1).map((line) => {
      const [title, deadline] = line.split(',')
      return { title, deadline }
    })
    const expectedOrder = [
      ...sampleRows,
      { title: 'Deadline crunch', deadline: today },
    ].sort((first, second) => first.deadline.localeCompare(second.deadline) || first.title.localeCompare(second.title))
    await waitFor(() => document.querySelectorAll('#assignment-list [data-assignment]').length === expectedOrder.length)
    const list = () => Array.from(document.querySelectorAll<HTMLElement>('#assignment-list [data-assignment]'))
    expect(list().map((row) => row.textContent?.includes('Deadline crunch') ? 'Deadline crunch' : row.textContent?.match(/Calculus problem set|Research summary|Programming lab|History reading notes/)?.[0]))
      .toEqual(expectedOrder.map((assignment) => assignment.title))

    const manual = document.querySelector<HTMLFormElement>('#assignment-form')!
    ;(manual.elements.namedItem('title') as HTMLInputElement).value = 'Seminar reflection'
    ;(manual.elements.namedItem('deadline') as HTMLInputElement).value = today
    ;(manual.elements.namedItem('estimated_minutes') as HTMLInputElement).value = '35'
    manual.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await waitFor(() => list().length === expectedOrder.length + 1)
    const seminar = list().find((row) => row.textContent?.includes('Seminar reflection'))!
    const estimate = seminar.querySelector<HTMLInputElement>('[data-assignment-field="estimate"]')!
    estimate.value = '50'
    estimate.dispatchEvent(new Event('change', { bubbles: true }))
    expect(list().find((row) => row.dataset.assignment === seminar.dataset.assignment)?.textContent).toContain('剩余 50 分钟')

    const budget = document.querySelector<HTMLInputElement>('#assignment-daily-minutes')!
    budget.value = '90'
    document.querySelector<HTMLButtonElement>('#replan-assignments')!.click()
    await waitFor(() => document.querySelectorAll('#assignment-blocks [data-block]').length > 0)
    const blocks = () => Array.from(document.querySelectorAll<HTMLElement>('#assignment-blocks [data-block]'))
    const totals = new Map<string, number>()
    for (const block of blocks()) {
      const date = block.querySelector<HTMLInputElement>('[data-block-field="date"]')!.value
      const minutes = Number(block.querySelector<HTMLInputElement>('[data-block-field="minutes"]')!.value)
      totals.set(date, (totals.get(date) ?? 0) + minutes)
    }
    expect([...totals.values()].every((total) => total <= 90)).toBe(true)
    expect(document.querySelector('#assignment-unscheduled')?.textContent).toContain('Deadline crunch')
    expect(document.querySelector('#assignment-unscheduled')?.textContent).toMatch(/98\d{2,}/)

    const seminarId = seminar.dataset.assignment!
    const seminarBlock = blocks().find((block) => block.dataset.assignmentId === seminarId)!
    const seminarDuration = seminarBlock.querySelector<HTMLInputElement>('[data-block-field="minutes"]')!
    seminarDuration.value = '45'
    seminarDuration.dispatchEvent(new Event('change', { bubbles: true }))
    expect(document.querySelector('#assignment-unscheduled')?.textContent).toContain('Seminar reflection：5 分钟')
    document.querySelector<HTMLButtonElement>('#replan-assignments')!.click()
    await waitFor(() => blocks().some((block) => block.dataset.assignmentId === seminarId && block.querySelector<HTMLInputElement>('[data-block-field="minutes"]')?.value === '50'))

    const calculus = list().find((row) => row.textContent?.includes('Calculus problem set'))!
    const calculusId = calculus.dataset.assignment!
    expect(calculus.textContent).toContain('剩余 150 分钟')
    const calculusBlocks = blocks().filter((block) => block.dataset.assignmentId === calculusId)
    expect(calculusBlocks.length).toBeGreaterThan(0)
    const longBlock = calculusBlocks.find((block) => block.querySelector<HTMLInputElement>('[data-block-field="minutes"]')?.value === '90')!
    const completedButton = longBlock.querySelector<HTMLButtonElement>('[data-complete-block]')!
    const completedId = longBlock.dataset.block
    completedButton.click()
    await waitFor(() => blocks().some((block) => block.dataset.block === completedId && block.textContent?.includes('已完成')))
    expect(list().find((row) => row.dataset.assignment === calculusId)?.textContent).toContain('剩余 60 分钟')
    document.querySelector<HTMLButtonElement>('#replan-assignments')!.click()
    await waitFor(() => blocks().some((block) => block.dataset.assignmentId === calculusId && block.textContent?.includes('已完成')))
    expect(blocks().filter((block) => block.dataset.assignmentId === calculusId && block.textContent?.includes('已完成'))).toHaveLength(1)
    expect(blocks().filter((block) => block.dataset.assignmentId === calculusId && !block.classList.contains('completed'))
      .reduce((total, block) => total + Number(block.querySelector<HTMLInputElement>('[data-block-field="minutes"]')!.value), 0)).toBe(60)

    document.querySelector<HTMLButtonElement>('#export-assignment-calendar')!.click()
    expect(downloads).toHaveLength(1)
    const calendar = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = () => reject(reader.error)
      reader.readAsText(downloads[0])
    })
    expect(calendar).toContain('BEGIN:VCALENDAR')
    expect(calendar).toContain('SUMMARY:学习：Calculus problem set')
    expect(calendar).toContain('SUMMARY:学习：Deadline crunch')
    expect(calendar.match(/BEGIN:VEVENT/g)).toHaveLength(blocks().filter((block) => !block.classList.contains('completed')).length)

    document.querySelector<HTMLButtonElement>('#print-assignment-checklist')!.click()
    expect(print).toHaveBeenCalledOnce()
  }, 15000)
})
