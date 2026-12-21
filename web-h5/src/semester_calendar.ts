export interface CalendarMeeting {
  id: string
  course: string
  weekday: number
  start: string
  end: string
  room: string
  weeks: number[] | null
  parity?: 'odd' | 'even' | null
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

export interface StudyGapCalendarPlan {
  id: number
  task: string
  date: string
  start: string
  end: string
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

const weekdayNames: Record<string, number> = {
  mon: 1, monday: 1, '星期一': 1, '周一': 1,
  tue: 2, tues: 2, tuesday: 2, '星期二': 2, '周二': 2,
  wed: 3, wednesday: 3, '星期三': 3, '周三': 3,
  thu: 4, thur: 4, thurs: 4, thursday: 4, '星期四': 4, '周四': 4,
  fri: 5, friday: 5, '星期五': 5, '周五': 5,
  sat: 6, saturday: 6, '星期六': 6, '周六': 6,
  sun: 7, sunday: 7, '星期日': 7, '星期天': 7, '周日': 7, '周天': 7,
}

function parseWeekday(value: string): number {
  const normalized = value.trim().toLowerCase().replace(/\s+/g, '')
  return /^[1-7]$/.test(normalized) ? Number(normalized) : weekdayNames[normalized] ?? 0
}

type WeekSelection = { weeks: number[] | null; parity: 'odd' | 'even' | null }

function parseWeekSelection(value: string, rowNumber?: number): WeekSelection {
  const normalized = value.trim().toLowerCase().replace(/\s+/g, ' ')
  if (!normalized) {
    const prefix = rowNumber === undefined ? '' : `第 ${rowNumber} 行`
    throw new Error(`${prefix}缺少教学周，请明确选择“每周”、单周/双周或指定周次。`)
  }
  if (['weekly', 'every week', 'each week', 'all weeks', '每周', '每个教学周'].includes(normalized)) {
    return { weeks: null, parity: null }
  }
  if (['odd', 'odd week', 'odd weeks', '单周', '奇数周'].includes(normalized)) return { weeks: null, parity: 'odd' }
  if (['even', 'even week', 'even weeks', '双周', '偶数周'].includes(normalized)) return { weeks: null, parity: 'even' }
  const weeks = new Set<number>()
  for (const part of value.split(/[;,，、]/).map((item) => item.trim()).filter(Boolean)) {
    const match = /^(\d+)(?:\s*-\s*(\d+))?$/.exec(part)
    if (!match) throw new Error(`第 ${rowNumber} 行教学周格式无效，请使用 1-4,6。`)
    const first = Number(match[1])
    const last = Number(match[2] ?? match[1])
    if (first < 1 || last < first || last > 52) throw new Error(`第 ${rowNumber} 行教学周必须是 1 到 52 之间的范围。`)
    for (let week = first; week <= last; week += 1) weeks.add(week)
  }
  return { weeks: [...weeks].sort((first, second) => first - second), parity: null }
}

export function parseWeeks(value: string): WeekSelection {
  return parseWeekSelection(value)
}

export function mapTimetableRows(rows: string[][], mapping: ColumnMapping, missingWeeks = ''): CalendarMeeting[] {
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
    const weekday = parseWeekday(value('weekday'))
    const start = value('start')
    const end = value('end')
    const course = value('course')
    if (!Number.isInteger(weekday) || weekday < 1 || weekday > 7) throw new Error(`第 ${rowNumber} 行星期请填写 1 到 7 或有效的星期名称。`)
    if (!timeIsValid(start) || !timeIsValid(end) || start >= end) throw new Error(`第 ${rowNumber} 行需要有效时间，且结束时间晚于开始时间。`)
    if (!course) throw new Error(`第 ${rowNumber} 行缺少课程名称。`)
    const selection = parseWeekSelection(value('weeks') || missingWeeks, rowNumber)
    return {
      id: `meeting-${index + 1}`,
      course,
      weekday,
      start,
      end,
      room: value('room'),
      ...selection,
    }
  })
}

function utcTimestamp(year: number, month: number, day: number, hour = 0, minute = 0, second = 0): number {
  const timestamp = new Date(0)
  timestamp.setUTCFullYear(year, month, day)
  timestamp.setUTCHours(hour, minute, second, 0)
  return timestamp.getTime()
}

function dateTimestamp(date: string): number {
  const [year, month, day] = date.split('-').map(Number)
  return utcTimestamp(year, month - 1, day)
}

function dateText(timestamp: number): string {
  const date = new Date(timestamp)
  return `${String(date.getUTCFullYear()).padStart(4, '0')}-${String(date.getUTCMonth() + 1).padStart(2, '0')}-${String(date.getUTCDate()).padStart(2, '0')}`
}

function addDays(date: string, days: number): string {
  return dateText(dateTimestamp(date) + days * 24 * 60 * 60 * 1000)
}

export function mondayOf(date: string): string {
  const weekday = new Date(dateTimestamp(date)).getUTCDay() || 7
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
  const termStart = dateTimestamp(options.termStart)
  const termEnd = dateTimestamp(options.termEnd)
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
      const parity = meeting.parity
      if ((weeks && !weeks.includes(week)) || (parity === 'odd' && week % 2 === 0) || (parity === 'even' && week % 2 === 1)
        || dateTimestamp(date) < termStart || dateTimestamp(date) > termEnd) continue
      occurrences.push({ ...eventDetails, parity, date, week })
    }
  }
  return occurrences.sort((first, second) => first.date.localeCompare(second.date) || first.start.localeCompare(second.start))
}

type ZoneParts = { year: number; month: number; day: number; hour: number; minute: number; second: number }
const zoneFormatters = new Map<string, Intl.DateTimeFormat>()

function zonePartsAt(instant: number, timeZone: string): ZoneParts {
  let formatter = zoneFormatters.get(timeZone)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-CA', {
      timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
    })
    zoneFormatters.set(timeZone, formatter)
  }
  const values = Object.fromEntries(formatter.formatToParts(new Date(instant)).map(({ type, value }) => [type, Number(value)]))
  return values as ZoneParts
}

function offsetAt(instant: number, timeZone: string): number {
  const parts = zonePartsAt(instant, timeZone)
  return utcTimestamp(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
    - Math.floor(instant / 1000) * 1000
}

function offsetText(offsetMs: number): string {
  const seconds = Math.round(offsetMs / 1000)
  const sign = seconds < 0 ? '-' : '+'
  const absolute = Math.abs(seconds)
  const hours = Math.floor(absolute / 3600)
  const minutes = Math.floor((absolute % 3600) / 60)
  const remainder = absolute % 60
  return `${sign}${String(hours).padStart(2, '0')}${String(minutes).padStart(2, '0')}${remainder ? String(remainder).padStart(2, '0') : ''}`
}

function compactDateTime(parts: ZoneParts): string {
  return `${String(parts.year).padStart(4, '0')}${String(parts.month).padStart(2, '0')}${String(parts.day).padStart(2, '0')}T${String(parts.hour).padStart(2, '0')}${String(parts.minute).padStart(2, '0')}${String(parts.second).padStart(2, '0')}`
}

function vtimezoneLines(
  options: Pick<SemesterOptions, 'termStart' | 'termEnd' | 'timeZone'>,
  eventDates?: string[],
): string[] {
  const startYear = Number(options.termStart.slice(0, 4)) - 1
  const endYear = Number(options.termEnd.slice(0, 4)) + 1
  const years = eventDates?.length
    ? [...new Set(eventDates.flatMap((date) => {
      const year = Number(date.slice(0, 4))
      return [year - 1, year, year + 1]
    }))].filter((year) => year >= 1 && year <= 9999).sort((first, second) => first - second)
    : Array.from({ length: endYear - startYear + 1 }, (_, index) => startYear + index)
      .filter((year) => year >= 1 && year <= 9999)
  const step = 6 * 60 * 60 * 1000
  const transitions: { instant: number; from: number; to: number }[] = []
  let previousEnd: number | undefined
  let previousOffsetAtEnd: number | undefined
  for (const year of years) {
    const start = utcTimestamp(year, 0, 1)
    const end = utcTimestamp(year + 1, 0, 1)
    const startOffset = offsetAt(start, options.timeZone)
    if (previousEnd !== undefined && previousOffsetAtEnd !== undefined && start > previousEnd
      && startOffset !== previousOffsetAtEnd) {
      transitions.push({ instant: start, from: previousOffsetAtEnd, to: startOffset })
    }
    let previousInstant = start
    let previousOffset = startOffset
    for (let sample = start + step; sample < end || (sample === end && year < 9999); sample += step) {
      const nextOffset = offsetAt(sample, options.timeZone)
      if (nextOffset !== previousOffset) {
        let low = previousInstant
        let high = sample
        while (high - low > 1000) {
          const middle = Math.floor((low + high) / 2000) * 1000
          if (offsetAt(middle, options.timeZone) === previousOffset) low = middle
          else high = middle
        }
        const instant = Math.ceil(high / 1000) * 1000
        const from = offsetAt(instant - 1000, options.timeZone)
        const to = offsetAt(instant, options.timeZone)
        if (!transitions.some((transition) => transition.instant === instant)) transitions.push({ instant, from, to })
        previousOffset = nextOffset
      }
      previousInstant = sample
    }
    previousEnd = end
    previousOffsetAtEnd = offsetAt(end, options.timeZone)
  }
  const lines = ['BEGIN:VTIMEZONE', `TZID:${escapeIcs(options.timeZone)}`, `X-LIC-LOCATION:${escapeIcs(options.timeZone)}`]
  if (!transitions.length) {
    const start = utcTimestamp(years[0], 0, 1)
    const parts = zonePartsAt(start, options.timeZone)
    const offset = offsetAt(start, options.timeZone)
    lines.push('BEGIN:STANDARD', `DTSTART:${compactDateTime(parts)}`, `TZOFFSETFROM:${offsetText(offset)}`, `TZOFFSETTO:${offsetText(offset)}`, 'END:STANDARD')
  } else {
    for (const transition of transitions) {
      const localBefore = new Date(transition.instant + transition.from)
      const parts = {
        year: localBefore.getUTCFullYear(), month: localBefore.getUTCMonth() + 1, day: localBefore.getUTCDate(),
        hour: localBefore.getUTCHours(), minute: localBefore.getUTCMinutes(), second: localBefore.getUTCSeconds(),
      }
      const daylight = transition.to > transition.from
      const zoneName = new Intl.DateTimeFormat('en', { timeZone: options.timeZone, timeZoneName: 'short' })
        .formatToParts(new Date(transition.instant)).find(({ type }) => type === 'timeZoneName')?.value ?? options.timeZone
      lines.push(
        `BEGIN:${daylight ? 'DAYLIGHT' : 'STANDARD'}`, `DTSTART:${compactDateTime(parts)}`,
        `TZOFFSETFROM:${offsetText(transition.from)}`, `TZOFFSETTO:${offsetText(transition.to)}`,
        `TZNAME:${escapeIcs(zoneName)}`, `END:${daylight ? 'DAYLIGHT' : 'STANDARD'}`,
      )
    }
  }
  lines.push('END:VTIMEZONE')
  return lines
}

function localDateTime(date: string, time: string): string {
  return `${date.replace(/-/g, '')}T${time.replace(':', '')}00`
}

function escapeIcs(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r\n|\r|\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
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
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:学期课表',
    `X-WR-TIMEZONE:${escapeIcs(options.timeZone)}`,
    ...vtimezoneLines(options),
  ]
  for (const event of occurrences) {
    lines.push(
      'BEGIN:VEVENT',
      `UID:${escapeIcs(`${event.id}-${event.date}`)}@smart-campus-assistant`,
      `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')}`,
      `DTSTART;TZID=${options.timeZone}:${localDateTime(event.date, event.start)}`,
      `DTEND;TZID=${options.timeZone}:${localDateTime(event.date, event.end)}`,
      `SUMMARY:${escapeIcs(event.course)}`,
    )
    if (event.room) lines.push(`LOCATION:${escapeIcs(event.room)}`)
    lines.push('END:VEVENT')
  }
  lines.push('END:VCALENDAR')
  return `${lines.flatMap(foldLine).join('\r\n')}\r\n`
}

export function exportStudyGapPlansCalendar(plans: StudyGapCalendarPlan[], timeZone: string): string {
  try {
    new Intl.DateTimeFormat('en', { timeZone })
  } catch {
    throw new Error('请选择有效的时区。')
  }
  for (const plan of plans) {
    const parsedDate = new Date(`${plan.date}T00:00:00Z`)
    if (!/^\d{4}-\d{2}-\d{2}$/.test(plan.date) || Number.isNaN(parsedDate.getTime())
      || parsedDate.toISOString().slice(0, 10) !== plan.date) {
      throw new Error('自习计划日期无效。')
    }
    if (!Number.isSafeInteger(plan.id)) throw new Error('自习计划 ID 无效。')
    if (!timeIsValid(plan.start) || !timeIsValid(plan.end) || plan.start >= plan.end) {
      throw new Error('自习计划时间无效。')
    }
  }
  const dates = plans.map(({ date }) => date).sort()
  const firstDate = dates[0] ?? '2000-01-01'
  const lastDate = dates[dates.length - 1] ?? firstDate
  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Nebula University//Study Gap Plan Calendar//EN',
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:自习计划',
    `X-WR-TIMEZONE:${escapeIcs(timeZone)}`,
    ...vtimezoneLines({ termStart: firstDate, termEnd: lastDate, timeZone }, dates),
  ]
  for (const plan of plans) {
    lines.push(
      'BEGIN:VEVENT',
      `UID:study-gap-plan-${plan.id}@smart-campus-assistant`,
      `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')}`,
      `DTSTART;TZID=${timeZone}:${localDateTime(plan.date, plan.start)}`,
      `DTEND;TZID=${timeZone}:${localDateTime(plan.date, plan.end)}`,
      `SUMMARY:${escapeIcs(plan.task)}`,
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR')
  return `${lines.flatMap(foldLine).join('\r\n')}\r\n`
}
