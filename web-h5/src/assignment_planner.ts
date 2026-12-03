export interface Assignment {
  id: string
  title: string
  deadline: string
  estimatedMinutes: number
  completedMinutes: number
}

export interface AssignmentBlock {
  id: string
  assignmentId: string
  date: string
  minutes: number
  completed: boolean
}

export interface UnscheduledWork {
  assignmentId: string
  minutes: number
}

const datePattern = /^\d{4}-\d{2}-\d{2}$/
const positiveMinutes = (value: unknown) => Number.isInteger(Number(value)) && Number(value) > 0

export function validDate(value: string): boolean {
  if (!datePattern.test(value)) return false
  const parsed = new Date(`${value}T12:00:00Z`)
  return !Number.isNaN(+parsed) && parsed.toISOString().slice(0, 10) === value
}

export function newAssignmentId(): string {
  return `assignment-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function newBlockId(): string {
  return `block-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function parseAssignmentCsv(csv: string): Assignment[] {
  const rows = parseCsvRows(csv).filter((row) => row.some((cell) => cell.trim()))
  if (rows.length < 2) throw new Error('CSV 需要表头和至少一项作业。')
  const headers = rows[0].map((header) => header.replace(/^\uFEFF/, '').trim().toLowerCase())
  const titleColumn = headers.indexOf('title')
  const deadlineColumn = headers.indexOf('deadline')
  const estimateColumn = headers.indexOf('estimated_minutes')
  const completedColumn = headers.indexOf('completed_minutes')
  if (titleColumn < 0 || deadlineColumn < 0 || estimateColumn < 0) {
    throw new Error('CSV 表头必须包含 title、deadline、estimated_minutes，可选 completed_minutes。')
  }
  return rows.slice(1).map((row, index) => {
    const title = row[titleColumn]?.trim() ?? ''
    const deadline = row[deadlineColumn]?.trim() ?? ''
    const estimatedMinutes = Number(row[estimateColumn])
    const completedMinutes = completedColumn < 0 || !row[completedColumn]?.trim() ? 0 : Number(row[completedColumn])
    if (!title || !validDate(deadline) || !positiveMinutes(estimatedMinutes) || !Number.isInteger(completedMinutes) || completedMinutes < 0 || completedMinutes > estimatedMinutes) {
      throw new Error(`CSV 第 ${index + 2} 行无效：请检查标题、日期和分钟数。`)
    }
    return { id: newAssignmentId(), title, deadline, estimatedMinutes, completedMinutes }
  })
}

function parseCsvRows(csv: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let index = 0; index < csv.length; index += 1) {
    const character = csv[index]
    if (character === '"' && quoted && csv[index + 1] === '"') {
      cell += '"'
      index += 1
    } else if (character === '"') {
      quoted = !quoted
    } else if (character === ',' && !quoted) {
      row.push(cell)
      cell = ''
    } else if ((character === '\n' || character === '\r') && !quoted) {
      if (character === '\r' && csv[index + 1] === '\n') index += 1
      row.push(cell)
      rows.push(row)
      row = []
      cell = ''
    } else {
      cell += character
    }
  }
  if (quoted) throw new Error('CSV 中有未闭合的引号。')
  if (cell || row.length) {
    row.push(cell)
    rows.push(row)
  }
  return rows
}

export function remainingMinutes(assignment: Assignment, blocks: AssignmentBlock[]): number {
  const completedInBlocks = blocks
    .filter((block) => block.assignmentId === assignment.id && block.completed)
    .reduce((total, block) => total + block.minutes, 0)
  return Math.max(0, assignment.estimatedMinutes - assignment.completedMinutes - completedInBlocks)
}

export function unscheduledWork(assignments: Assignment[], blocks: AssignmentBlock[]): UnscheduledWork[] {
  return assignments.flatMap((assignment) => {
    const openMinutes = blocks
      .filter((block) => block.assignmentId === assignment.id && !block.completed)
      .reduce((total, block) => total + block.minutes, 0)
    const minutes = Math.max(0, remainingMinutes(assignment, blocks) - openMinutes)
    return minutes ? [{ assignmentId: assignment.id, minutes }] : []
  })
}

export function dailyMinutes(blocks: AssignmentBlock[], includeCompleted = false): Map<string, number> {
  const totals = new Map<string, number>()
  for (const block of blocks) {
    if (!includeCompleted && block.completed) continue
    totals.set(block.date, (totals.get(block.date) ?? 0) + block.minutes)
  }
  return totals
}

export function planAssignments(
  assignments: Assignment[],
  blocks: AssignmentBlock[],
  budget: number,
  startDate: string,
): { blocks: AssignmentBlock[]; unscheduled: UnscheduledWork[] } {
  if (!positiveMinutes(budget) || !validDate(startDate)) throw new Error('请填写有效的每日分钟数和开始日期。')
  const completed = blocks.filter((block) => block.completed)
  const used = dailyMinutes(completed, true)
  const planned: AssignmentBlock[] = [...completed]
  const ordered = [...assignments].sort((a, b) => a.deadline.localeCompare(b.deadline) || a.title.localeCompare(b.title))
  for (const assignment of ordered) {
    let remaining = remainingMinutes(assignment, completed)
    for (let date = startDate; date <= assignment.deadline && remaining > 0; date = nextDate(date)) {
      const available = Math.max(0, budget - (used.get(date) ?? 0))
      if (!available) continue
      const minutes = Math.min(available, remaining)
      planned.push({ id: newBlockId(), assignmentId: assignment.id, date, minutes, completed: false })
      used.set(date, (used.get(date) ?? 0) + minutes)
      remaining -= minutes
    }
  }
  return { blocks: planned, unscheduled: unscheduledWork(assignments, planned) }
}

function nextDate(date: string): string {
  const next = new Date(`${date}T12:00:00Z`)
  next.setUTCDate(next.getUTCDate() + 1)
  return next.toISOString().slice(0, 10)
}

function escapeIcs(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
}

export function exportAssignmentCalendar(blocks: AssignmentBlock[], assignments: Assignment[]): string {
  const byId = new Map(assignments.map((assignment) => [assignment.id, assignment]))
  const events = blocks.filter((block) => !block.completed).map((block) => {
    const assignment = byId.get(block.assignmentId)
    if (!assignment) return ''
    const [year, month, day] = block.date.split('-')
    const start = `${year}${month}${day}`
    const endDate = nextDate(block.date)
    const [endYear, endMonth, endDay] = endDate.split('-')
    const end = `${endYear}${endMonth}${endDay}`
    return `BEGIN:VEVENT\r\nUID:${escapeIcs(block.id)}@nebula-campus\r\nDTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')}\r\nDTSTART;VALUE=DATE:${start}\r\nDTEND;VALUE=DATE:${end}\r\nSUMMARY:${escapeIcs(`学习：${assignment.title}（${block.minutes} 分钟）`)}\r\nDESCRIPTION:${escapeIcs(`截止日期：${assignment.deadline}`)}\r\nEND:VEVENT`
  }).filter(Boolean)
  return foldIcsLines(`BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Nebula Campus//Assignment Study Plan//ZH\r\nCALSCALE:GREGORIAN\r\n${events.join('\r\n')}\r\nEND:VCALENDAR\r\n`)
}

function foldIcsLines(calendar: string): string {
  return calendar.split('\r\n').map((line) => {
    let result = ''
    let segment = ''
    let bytes = 0
    for (const character of line) {
      const size = new TextEncoder().encode(character).length
      if (bytes + size > 75) {
        result += `${segment}\r\n`
        segment = ` ${character}`
        bytes = 1 + size
      } else {
        segment += character
        bytes += size
      }
    }
    return result + segment
  }).join('\r\n')
}
