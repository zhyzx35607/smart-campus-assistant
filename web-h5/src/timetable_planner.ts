export const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export interface ClassMeeting {
  id: string
  weekday: number
  start: string
  end: string
  room: string
  course: string
}

export interface StudySession {
  id: string
  date: string
  start: string
  end: string
  title: string
}

export interface PlannerData {
  classes: ClassMeeting[]
  sessions: StudySession[]
}

export interface StudySuggestion {
  date: string
  weekday: number
  start: string
  end: string
}

export const newId = (kind: string) => `${kind}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`

export const validTime = (value: string) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value)

export function parseTimetableCsv(source: string): ClassMeeting[] {
  source = source.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false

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
  if (quoted) throw new Error('CSV 文件中有未闭合的双引号。')
  row.push(field.trim())
  if (row.some((cell) => cell)) rows.push(row)
  if (rows.length < 2) throw new Error('CSV 需要表头和至少一节课程。')

  const headers = rows[0].map((header) => header.toLowerCase())
  const columns = ['weekday', 'start', 'end', 'room', 'course']
  const indexes = columns.map((column) => headers.indexOf(column))
  if (indexes.some((index) => index < 0)) {
    throw new Error('CSV 表头必须包含 weekday,start,end,room,course。')
  }

  return rows.slice(1).map((cells, index) => {
    const values = indexes.map((column) => cells[column] ?? '')
    const [weekdayText, start, end, room, course] = values
    const weekday = Number(weekdayText)
    if (!Number.isInteger(weekday) || weekday < 1 || weekday > 7) {
      throw new Error(`第 ${index + 2} 行 weekday 必须是 1 到 7（周一到周日）。`)
    }
    if (!validTime(start) || !validTime(end) || start >= end) {
      throw new Error(`第 ${index + 2} 行需要有效时间，且 end 晚于 start。`)
    }
    if (!course) throw new Error(`第 ${index + 2} 行缺少 course。`)
    return { id: newId('class'), weekday, start, end, room, course }
  })
}

export function overlappingClasses(classes: ClassMeeting[]): [ClassMeeting, ClassMeeting][] {
  const conflicts: [ClassMeeting, ClassMeeting][] = []
  for (let weekday = 1; weekday <= 7; weekday += 1) {
    const day = classes.filter((meeting) => meeting.weekday === weekday).sort((a, b) => a.start.localeCompare(b.start))
    for (let first = 0; first < day.length; first += 1) {
      for (let second = first + 1; second < day.length && day[second].start < day[first].end; second += 1) {
        conflicts.push([day[first], day[second]])
      }
    }
  }
  return conflicts
}

const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3))
const clock = (value: number) => `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`

function addDays(date: string, days: number): string {
  const [year, month, day] = date.split('-').map(Number)
  const next = new Date(Date.UTC(year, month - 1, day + days))
  return next.toISOString().slice(0, 10)
}

function weekdayOf(date: string): number {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day)).getUTCDay() || 7
}

export function mondayOf(date: string): string {
  return addDays(date, 1 - weekdayOf(date))
}

export function findStudySuggestions(
  classes: ClassMeeting[],
  sessions: StudySession[],
  weekStart: string,
  duration: number,
  windowStart: string,
  windowEnd: string,
): StudySuggestion[] {
  if (!Number.isInteger(duration) || duration <= 0 || !validTime(windowStart) || !validTime(windowEnd) || windowStart >= windowEnd) return []
  const from = minutes(windowStart)
  const until = minutes(windowEnd)
  const suggestions: StudySuggestion[] = []

  for (let weekday = 1; weekday <= 7; weekday += 1) {
    const date = addDays(weekStart, weekday - 1)
    const occupied = [
      ...classes.filter((meeting) => meeting.weekday === weekday).map((meeting) => ({ start: minutes(meeting.start), end: minutes(meeting.end) })),
      ...sessions.filter((session) => session.date === date).map((session) => ({ start: minutes(session.start), end: minutes(session.end) })),
    ].sort((a, b) => a.start - b.start)
    let cursor = from
    for (const interval of occupied) {
      const slotStart = Math.ceil(cursor / 15) * 15
      if (slotStart + duration <= Math.min(interval.start, until)) {
        suggestions.push({ date, weekday, start: clock(slotStart), end: clock(slotStart + duration) })
      }
      cursor = Math.max(cursor, interval.end)
      if (cursor >= until) break
    }
    const slotStart = Math.ceil(cursor / 15) * 15
    if (slotStart + duration <= until) suggestions.push({ date, weekday, start: clock(slotStart), end: clock(slotStart + duration) })
  }
  return suggestions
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

function foldIcsLine(line: string): string[] {
  const lines: string[] = []
  let current = ''
  let octets = 0
  for (const character of line) {
    const size = new TextEncoder().encode(character).length
    if (octets + size > 75) {
      lines.push(current)
      current = ' '
      octets = 1
    }
    current += character
    octets += size
  }
  lines.push(current)
  return lines
}

export function exportCalendar(data: PlannerData, weekStart: string, timeZone: string): string {
  const events = [
    ...data.classes.map((meeting) => ({
      id: `${meeting.id}-${addDays(weekStart, meeting.weekday - 1)}`,
      date: addDays(weekStart, meeting.weekday - 1),
      start: meeting.start,
      end: meeting.end,
      title: meeting.course,
      location: meeting.room,
    })),
    ...data.sessions.filter((session) => weekdayOf(session.date) >= 1 && session.date >= weekStart && session.date <= addDays(weekStart, 6)).map((session) => ({
      id: session.id,
      date: session.date,
      start: session.start,
      end: session.end,
      title: session.title,
      location: '',
    })),
  ]
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Nebula University//Study Planner//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'X-WR-CALNAME:Campus study planner',
  ]
  events.forEach((event) => {
    lines.push(
      'BEGIN:VEVENT',
      `UID:${escapeIcs(event.id)}@smart-campus-assistant`,
      `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')}`,
      `DTSTART:${localTimeAsUtc(event.date, event.start, timeZone)}`,
      `DTEND:${localTimeAsUtc(event.date, event.end, timeZone)}`,
      `SUMMARY:${escapeIcs(event.title)}`,
    )
    if (event.location) lines.push(`LOCATION:${escapeIcs(event.location)}`)
    lines.push('END:VEVENT')
  })
  lines.push('END:VCALENDAR')
  return `${lines.flatMap(foldIcsLine).join('\r\n')}\r\n`
}
