export interface CalendarMeeting {
  id: string
  course: string
  weekday: number
  start: string
  end: string
  room: string
  weeks: number[] | null
}

export interface CalendarOccurrence extends Omit<CalendarMeeting, 'weeks'> {
  date: string
  week: number
}

export interface ColumnMapping {
  course: string
  weekday: string
  start: string
  end: string
  room: string
  weeks: string
}

export interface SemesterOptions {
  termStart: string
  termEnd: string
  teachingWeeks: number
  timeZone: string
}

export function parseCsv(source: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  source = source.replace(/^\uFEFF/, '')

  for (let index = 0; index < source.length; index += 1) {
    const character = source[index]
    if (quoted) {
      if (character === '"' && source[index + 1] === '"') {
        field += '"'
        index += 1
      } else if (character === '"') {
        quoted = false
      } else {
        field += character
      }
    } else if (character === '"' && !field) {
      quoted = true
    } else if (character === ',') {
      row.push(field.trim())
      field = ''
    } else if (character === '\n' || character === '\r') {
      if (character === '\r' && source[index + 1] === '\n') index += 1
      row.push(field.trim())
      if (row.some((cell) => cell)) rows.push(row)
      row = []
      field = ''
    } else {
      field += character
    }
  }
  if (quoted) throw new Error('CSV 中有未闭合的双引号。')
  row.push(field.trim())
  if (row.some((cell) => cell)) rows.push(row)
  if (rows.length < 2) throw new Error('CSV 需要表头和至少一节课程。')
  return rows
}

const timeIsValid = (value: string) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value)

function parseWeekSelection(value: string, rowNumber: number): number[] | null {
  if (!value.trim()) return null
  const weeks = new Set<number>()
  for (const part of value.split(/[;,，、]/).map((item) => item.trim()).filter(Boolean)) {
    const match = /^(\d+)(?:\s*-\s*(\d+))?$/.exec(part)
    if (!match) throw new Error(`第 ${rowNumber} 行教学周格式无效，请使用 1-4,6。`)
    const first = Number(match[1])
    const last = Number(match[2] ?? match[1])
    if (first < 1 || last < first || last > 52) throw new Error(`第 ${rowNumber} 行教学周必须是 1 到 52 之间的范围。`)
    for (let week = first; week <= last; week += 1) weeks.add(week)
  }
  return [...weeks].sort((first, second) => first - second)
}

export function mapTimetableRows(rows: string[][], mapping: ColumnMapping): CalendarMeeting[] {
  const headers = rows[0]
  const indexes = Object.fromEntries(
    (Object.keys(mapping) as (keyof ColumnMapping)[])
      .map((key) => [key, mapping[key] ? headers.indexOf(mapping[key]) : -1]),
  ) as Record<keyof ColumnMapping, number>
  for (const key of ['course', 'weekday', 'start', 'end', 'room'] as const) {
    if (indexes[key] < 0) throw new Error(`请为${{ course: '课程', weekday: '星期', start: '开始时间', end: '结束时间', room: '教室' }[key]}选择 CSV 列。`)
  }

  return rows.slice(1).map((cells, index) => {
    const rowNumber = index + 2
    const value = (key: keyof ColumnMapping) => indexes[key] < 0 ? '' : (cells[indexes[key]] ?? '').trim()
    const weekday = Number(value('weekday'))
    const start = value('start')
    const end = value('end')
    const course = value('course')
    if (!Number.isInteger(weekday) || weekday < 1 || weekday > 7) throw new Error(`第 ${rowNumber} 行 weekday 必须是 1 到 7（周一到周日）。`)
    if (!timeIsValid(start) || !timeIsValid(end) || start >= end) throw new Error(`第 ${rowNumber} 行需要有效时间，且结束时间晚于开始时间。`)
    if (!course) throw new Error(`第 ${rowNumber} 行缺少课程名称。`)
    return {
      id: `meeting-${index + 1}`,
      course,
      weekday,
      start,
      end,
      room: value('room'),
      weeks: parseWeekSelection(value('weeks'), rowNumber),
    }
  })
}

function addDays(date: string, days: number): string {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10)
}

export function mondayOf(date: string): string {
  const [year, month, day] = date.split('-').map(Number)
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay() || 7
  return addDays(date, 1 - weekday)
}

export function validateSemesterOptions(options: SemesterOptions): void {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(options.termStart) || !/^\d{4}-\d{2}-\d{2}$/.test(options.termEnd)
    || Number.isNaN(Date.parse(`${options.termStart}T00:00:00Z`)) || Number.isNaN(Date.parse(`${options.termEnd}T00:00:00Z`))) {
    throw new Error('请选择有效的学期开始和结束日期。')
  }
  if (options.termEnd < options.termStart) throw new Error('学期结束日期不能早于开始日期。')
  if (!Number.isInteger(options.teachingWeeks) || options.teachingWeeks < 1 || options.teachingWeeks > 52) {
    throw new Error('教学周数需为 1 到 52 的整数。')
  }
  try {
    new Intl.DateTimeFormat('en', { timeZone: options.timeZone })
  } catch {
    throw new Error('请选择有效的时区。')
  }
}

export function expandSemester(meetings: CalendarMeeting[], options: SemesterOptions): CalendarOccurrence[] {
  validateSemesterOptions(options)
  const firstMonday = mondayOf(options.termStart)
  for (const meeting of meetings) {
    if (meeting.weeks?.some((week) => week > options.teachingWeeks)) {
      throw new Error(`${meeting.course} 的教学周超出本学期设置的 ${options.teachingWeeks} 周。`)
    }
  }
  const occurrences: CalendarOccurrence[] = []
  for (const meeting of meetings) {
    const { weeks, ...eventDetails } = meeting
    for (let week = 1; week <= options.teachingWeeks; week += 1) {
      const date = addDays(firstMonday, (week - 1) * 7 + meeting.weekday - 1)
      if ((weeks && !weeks.includes(week)) || date < options.termStart || date > options.termEnd) continue
      occurrences.push({ ...eventDetails, date, week })
    }
  }
  return occurrences.sort((first, second) => first.date.localeCompare(second.date) || first.start.localeCompare(second.start))
}

function localTimeAsUtc(date: string, time: string, timeZone: string): string {
  const [year, month, day] = date.split('-').map(Number)
  const [hour, minute] = time.split(':').map(Number)
  const desired = Date.UTC(year, month - 1, day, hour, minute)
  const formatter = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  })
  let instant = desired
  for (let pass = 0; pass < 3; pass += 1) {
    const parts = Object.fromEntries(formatter.formatToParts(new Date(instant)).map(({ type, value }) => [type, Number(value)]))
    const renderedAsUtc = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
    instant += desired - renderedAsUtc
  }
  return new Date(instant).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')
}

function escapeIcs(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
}

function foldLine(line: string): string[] {
  const folded: string[] = []
  let current = ''
  let octets = 0
  for (const character of line) {
    const size = new TextEncoder().encode(character).length
    if (octets + size > 75) {
      folded.push(current)
      current = ' '
      octets = 1
    }
    current += character
    octets += size
  }
  folded.push(current)
  return folded
}

export function exportSemesterCalendar(
  occurrences: CalendarOccurrence[],
  options: SemesterOptions,
): string {
  validateSemesterOptions(options)
  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Nebula University//Class Calendar//EN',
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:Class timetable',
    `X-WR-TIMEZONE:${escapeIcs(options.timeZone)}`,
  ]
  for (const event of occurrences) {
    lines.push(
      'BEGIN:VEVENT',
      `UID:${escapeIcs(`${event.id}-${event.date}`)}@smart-campus-assistant`,
      `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')}`,
      `DTSTART:${localTimeAsUtc(event.date, event.start, options.timeZone)}`,
      `DTEND:${localTimeAsUtc(event.date, event.end, options.timeZone)}`,
      `SUMMARY:${escapeIcs(event.course)}`,
    )
    if (event.room) lines.push(`LOCATION:${escapeIcs(event.room)}`)
    lines.push('END:VEVENT')
  }
  lines.push('END:VCALENDAR')
  return `${lines.flatMap(foldLine).join('\r\n')}\r\n`
}
