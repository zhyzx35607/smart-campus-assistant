import type { CalendarOccurrence } from './semester_calendar'

export interface StudyTimeSlot {
  start: string
  end: string
  durationMinutes: number
}

interface MinuteInterval {
  start: number
  end: number
}

const timePattern = /^(?:[01]\d|2[0-3]):[0-5]\d$/

function parseTime(value: unknown, label: string): number {
  if (typeof value !== 'string' || !timePattern.test(value)) {
    throw new Error(`${label} must be a valid 24-hour time in HH:mm format.`)
  }
  const [hour, minute] = value.split(':').map(Number)
  return hour * 60 + minute
}

function formatTime(minutes: number): string {
  const hour = Math.floor(minutes / 60)
  const minute = minutes % 60
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`
}

function isValidDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const timestamp = Date.parse(`${value}T00:00:00Z`)
  return Number.isFinite(timestamp) && new Date(timestamp).toISOString().slice(0, 10) === value
}

export function findFreeStudySlots(
  events: CalendarOccurrence[],
  date: string,
  rangeStart: string,
  rangeEnd: string,
  minimumMinutes: number,
): StudyTimeSlot[] {
  if (!Array.isArray(events)) throw new Error('Calendar occurrences must be an array.')
  if (!isValidDate(date)) throw new Error('Date must be a valid YYYY-MM-DD calendar date.')

  const rangeStartMinutes = parseTime(rangeStart, 'Range start')
  const rangeEndMinutes = parseTime(rangeEnd, 'Range end')
  if (rangeEndMinutes <= rangeStartMinutes) throw new Error('Range end must be later than range start.')
  if (!Number.isInteger(minimumMinutes) || minimumMinutes < 0) {
    throw new Error('Minimum duration must be a non-negative whole number of minutes.')
  }

  const busyIntervals: MinuteInterval[] = []
  for (const event of events) {
    if (!event || typeof event !== 'object') throw new Error('Calendar occurrence is invalid.')
    if (event.date !== date) continue

    const start = parseTime(event.start, `Occurrence start on ${date}`)
    const end = parseTime(event.end, `Occurrence end on ${date}`)
    if (end <= start) throw new Error(`Occurrence end on ${date} must be later than its start.`)

    const clippedStart = Math.max(start, rangeStartMinutes)
    const clippedEnd = Math.min(end, rangeEndMinutes)
    if (clippedStart < clippedEnd) busyIntervals.push({ start: clippedStart, end: clippedEnd })
  }

  busyIntervals.sort((first, second) => first.start - second.start || first.end - second.end)
  const mergedIntervals: MinuteInterval[] = []
  for (const interval of busyIntervals) {
    const previous = mergedIntervals[mergedIntervals.length - 1]
    if (!previous || interval.start > previous.end) {
      mergedIntervals.push({ ...interval })
    } else {
      previous.end = Math.max(previous.end, interval.end)
    }
  }

  const freeSlots: StudyTimeSlot[] = []
  let cursor = rangeStartMinutes
  const addSlot = (end: number) => {
    const durationMinutes = end - cursor
    if (durationMinutes >= minimumMinutes && durationMinutes > 0) {
      freeSlots.push({ start: formatTime(cursor), end: formatTime(end), durationMinutes })
    }
  }

  for (const interval of mergedIntervals) {
    addSlot(interval.start)
    cursor = Math.max(cursor, interval.end)
  }
  addSlot(rangeEndMinutes)

  return freeSlots
}
