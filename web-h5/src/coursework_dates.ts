export function courseworkDateKey(value: string, timeZone: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 10)
  try {
    const parts = new Intl.DateTimeFormat('en', {
      timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(date)
    const values = Object.fromEntries(parts.map(({ type, value: part }) => [type, part]))
    return `${values.year}-${values.month}-${values.day}`
  } catch {
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
    return local.toISOString().slice(0, 10)
  }
}

function dateKeyDate(value: string): Date {
  const [year, month, day] = value.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day))
}

export function offsetCourseworkDateKey(value: string, days: number): string {
  const date = dateKeyDate(value)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function courseworkWeekDateKeys(now: Date, timeZone: string): string[] {
  const today = courseworkDateKey(now.toISOString(), timeZone)
  const todayDate = dateKeyDate(today)
  const daysFromMonday = (todayDate.getUTCDay() + 6) % 7
  const monday = offsetCourseworkDateKey(today, -daysFromMonday)
  return Array.from({ length: 7 }, (_, index) => offsetCourseworkDateKey(monday, index))
}

export function formatCourseworkWeekDate(value: string, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat('zh-CN', { ...options, timeZone: 'UTC' }).format(dateKeyDate(value))
}
