export interface Assignment {
  id: string
  title: string
  deadline: string
  estimatedMinutes: number
  completedMinutes: number
  dueAt?: string
  course?: string
  courseId?: string
  kind?: 'assignment' | 'exam' | string
  type?: string
  notes?: string
  steps?: AssignmentStep[]
  priority?: number
  completed?: boolean
}

export interface AssignmentStep {
  id: string
  text: string
  completed: boolean
}

const datePattern = /^\d{4}-\d{2}-\d{2}$/
const dateTimePattern = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/
const positiveMinutes = (value: unknown) => Number.isInteger(Number(value)) && Number(value) > 0

export function validDate(value: string): boolean {
  if (!datePattern.test(value)) return false
  const parsed = new Date(`${value}T12:00:00Z`)
  return !Number.isNaN(+parsed) && parsed.toISOString().slice(0, 10) === value
}

/** Validate a datetime-local value as a real local wall time. */
export function validDateTime(value: string): boolean {
  const match = dateTimePattern.exec(value)
  if (!match) return false
  const [, year, month, day, hour, minute] = match.map(Number)
  const parsed = new Date(0)
  parsed.setFullYear(year, month - 1, day)
  parsed.setHours(hour, minute, 0, 0)
  return parsed.getFullYear() === year && parsed.getMonth() === month - 1
    && parsed.getDate() === day && parsed.getHours() === hour && parsed.getMinutes() === minute
}

export function newAssignmentId(): string {
  return `assignment-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function newAssignmentStepId(): string {
  return `step-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function parseAssignmentCsv(csv: string): Assignment[] {
  const rows = parseCsvRows(csv).filter((row) => row.some((cell) => cell.trim()))
  if (rows.length < 2) throw new Error('CSV 需要表头和至少一项作业。')
  const headers = rows[0].map((header) => header.replace(/^\uFEFF/, '').trim().toLowerCase())
  const titleColumn = headers.indexOf('title')
  const deadlineColumn = headers.indexOf('deadline')
  const estimateColumn = headers.indexOf('estimated_minutes')
  const completedColumn = headers.indexOf('completed_minutes')
  const dueAtColumn = headers.indexOf('due_at')
  const courseColumn = headers.indexOf('course')
  const courseIdColumn = headers.indexOf('course_id')
  const kindColumn = headers.indexOf('kind')
  const typeColumn = headers.indexOf('type')
  const notesColumn = headers.indexOf('notes')
  const priorityColumn = headers.indexOf('priority')
  const stepsColumn = headers.indexOf('steps')
  if (titleColumn < 0 || deadlineColumn < 0 || estimateColumn < 0) {
    throw new Error('CSV 表头必须包含 title、deadline、estimated_minutes，可选 completed_minutes。')
  }
  return rows.slice(1).map((row, index) => {
    const title = row[titleColumn]?.trim() ?? ''
    const deadline = row[deadlineColumn]?.trim() ?? ''
    const estimatedMinutes = Number(row[estimateColumn])
    const completedMinutes = completedColumn < 0 || !row[completedColumn]?.trim() ? 0 : Number(row[completedColumn])
    const dueAt = dueAtColumn < 0 ? '' : row[dueAtColumn]?.trim() ?? ''
    const priority = priorityColumn < 0 || !row[priorityColumn]?.trim() ? 3 : Number(row[priorityColumn])
    const kind = kindColumn >= 0 ? row[kindColumn]?.trim() : row[typeColumn]?.trim()
    if (!title || (deadline && !validDate(deadline)) || !positiveMinutes(estimatedMinutes) || !Number.isInteger(completedMinutes) || completedMinutes < 0 || completedMinutes > estimatedMinutes) {
      throw new Error(`CSV 第 ${index + 2} 行无效：请检查标题、日期和分钟数。`)
    }
    if ((dueAt && !validDateTime(dueAt)) || !Number.isInteger(priority) || priority < 1 || priority > 5) {
      throw new Error(`CSV 第 ${index + 2} 行无效：请检查截止时间和优先级（1–5）。`)
    }
    return {
      id: newAssignmentId(), title, deadline, estimatedMinutes, completedMinutes,
      ...(dueAt ? { dueAt } : {}),
      ...(courseColumn >= 0 && row[courseColumn]?.trim() ? { course: row[courseColumn].trim() } : {}),
      ...(courseIdColumn >= 0 && row[courseIdColumn]?.trim() ? { courseId: row[courseIdColumn].trim() } : {}),
      ...(kind ? { kind } : {}),
      ...(typeColumn >= 0 && row[typeColumn]?.trim() ? { type: row[typeColumn].trim() } : {}),
      ...(notesColumn >= 0 && row[notesColumn]?.trim() ? { notes: row[notesColumn].trim() } : {}),
      priority,
      completed: false,
      steps: stepsColumn < 0 ? [] : (row[stepsColumn] ?? '').split('|').map((text) => text.trim()).filter(Boolean)
        .map((text) => ({ id: newAssignmentStepId(), text, completed: false })),
    }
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

function nextDate(date: string): string {
  const next = new Date(`${date}T12:00:00Z`)
  next.setUTCDate(next.getUTCDate() + 1)
  return next.toISOString().slice(0, 10)
}

export type AssignmentFilter = 'upcoming' | 'overdue' | 'completed'

function dueDate(assignment: Assignment): Date {
  if (!validDate(assignment.deadline)) return new Date(Number.NaN)
  const localDateTime = (year: number, month: number, day: number, hour: number, minute: number) => {
    const value = new Date(0)
    value.setFullYear(year, month - 1, day)
    value.setHours(hour, minute, 0, 0)
    return value
  }
  if (assignment.dueAt && validDateTime(assignment.dueAt)) {
    const [date, time] = assignment.dueAt.split('T')
    const [year, month, day] = date.split('-').map(Number)
    const [hour, minute] = time.split(':').map(Number)
    return localDateTime(year, month, day, hour, minute)
  }
  const [year, month, day] = assignment.deadline.split('-').map(Number)
  // A date-only legacy deadline remains due through the end of that local day.
  const value = localDateTime(year, month, day, 23, 59)
  value.setSeconds(59, 999)
  return value
}

export function assignmentOverdue(assignment: Assignment, now = new Date()): boolean {
  return !assignment.completed && dueDate(assignment).getTime() < now.getTime()
}

export function filterAssignments(
  assignments: Assignment[], filter: AssignmentFilter, now = new Date(),
): Assignment[] {
  const filtered = assignments.filter((assignment) => {
    if (filter === 'completed') return Boolean(assignment.completed)
    if (assignment.completed) return false
    if (!assignment.deadline) return filter === 'upcoming'
    return filter === 'overdue'
      ? assignmentOverdue(assignment, now)
      : dueDate(assignment).getTime() >= now.getTime()
  })
  return filtered.sort((a, b) => {
    const aDue = dueDate(a).getTime()
    const bDue = dueDate(b).getTime()
    const dueOrder = Number.isNaN(aDue) ? (Number.isNaN(bDue) ? 0 : 1)
      : Number.isNaN(bDue) ? -1 : aDue - bDue
    return dueOrder || (b.priority ?? 3) - (a.priority ?? 3) || a.title.localeCompare(b.title)
  })
}

function escapeIcs(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
}

function formatUtc(value: Date): string {
  return `${value.getUTCFullYear()}${String(value.getUTCMonth() + 1).padStart(2, '0')}`
    + `${String(value.getUTCDate()).padStart(2, '0')}T${String(value.getUTCHours()).padStart(2, '0')}`
    + `${String(value.getUTCMinutes()).padStart(2, '0')}00Z`
}

/** Export selected coursework deadlines. Timed entries encode the browser's local wall time as UTC. */
export function exportDeadlinesCalendar(assignments: Assignment[], selectedIds?: Iterable<string>): string {
  const selected = selectedIds === undefined ? null : new Set(selectedIds)
  const timestamp = formatUtc(new Date())
  const events = assignments.filter((assignment) => !selected || selected.has(assignment.id)).map((assignment) => {
    if (!validDate(assignment.deadline)) throw new Error(`作业“${assignment.title}”的截止日期无效。`)
    const due = dueDate(assignment)
    if (Number.isNaN(due.getTime())) throw new Error(`作业“${assignment.title}”的截止日期无效。`)
    const timed = Boolean(assignment.dueAt && validDateTime(assignment.dueAt))
    const [year, month, day] = assignment.deadline.split('-')
    const next = nextDate(assignment.deadline)
    const [endYear, endMonth, endDay] = next.split('-')
    const dateLines = timed
      ? `DTSTART:${formatUtc(due)}`
      : `DTSTART;VALUE=DATE:${year}${month}${day}\r\nDTEND;VALUE=DATE:${endYear}${endMonth}${endDay}`
    const description = [
      assignment.course ? `课程：${assignment.course}` : '',
      assignment.notes?.trim() ?? '',
    ].filter(Boolean).join('\n')
    return [
      'BEGIN:VEVENT',
      `UID:${escapeIcs(encodeURIComponent(assignment.id))}@nebula-campus`,
      `DTSTAMP:${timestamp}`,
      dateLines,
      `SUMMARY:${escapeIcs(`作业截止：${assignment.title}`)}`,
      ...(description ? [`DESCRIPTION:${escapeIcs(description)}`] : []),
      'END:VEVENT',
    ].join('\r\n')
  })
  return foldIcsLines([
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Nebula Campus//Coursework Deadlines//ZH',
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', ...events, 'END:VCALENDAR', '',
  ].join('\r\n'))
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
