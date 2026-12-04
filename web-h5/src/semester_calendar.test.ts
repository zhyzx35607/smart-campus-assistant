import { describe, expect, it } from 'vitest'
import { expandSemester, exportSemesterCalendar, mapTimetableRows, parseCsv } from './semester_calendar'

describe('semester class calendar', () => {
  it('maps CSV columns and expands selected teaching weeks within term boundaries', () => {
    const rows = parseCsv('Course Name,Day,From,To,Classroom,Teaching Weeks\nBiology,1,09:00,10:00,Science 204,"1,3"\nStudio,2,13:00,14:00,Arts 12,')
    const meetings = mapTimetableRows(rows, {
      course: 'Course Name', weekday: 'Day', start: 'From', end: 'To', room: 'Classroom', weeks: 'Teaching Weeks',
    })
    const events = expandSemester(meetings, {
      termStart: '2026-01-07', termEnd: '2026-01-25', teachingWeeks: 3, timeZone: 'America/New_York',
    })

    expect(events.map(({ course, date, week }) => [course, date, week])).toEqual([
      ['Studio', '2026-01-13', 2],
      ['Biology', '2026-01-19', 3],
      ['Studio', '2026-01-20', 3],
    ])
    expect(events.some((event) => event.date < '2026-01-07' || event.date > '2026-01-25')).toBe(false)
  })

  it('exports course details at the selected timezone with UTC-aware timestamps', () => {
    const [event] = expandSemester([{
      id: 'meeting-1', course: 'Biology', weekday: 1, start: '09:00', end: '10:30', room: 'Science 204', weeks: null,
    }], { termStart: '2026-01-05', termEnd: '2026-01-05', teachingWeeks: 1, timeZone: 'America/New_York' })
    const calendar = exportSemesterCalendar([event], {
      termStart: '2026-01-05', termEnd: '2026-01-05', teachingWeeks: 1, timeZone: 'America/New_York',
    })

    expect(calendar).toContain('BEGIN:VTIMEZONE')
    expect(calendar).toContain('TZID:America/New_York')
    expect(calendar).toContain('DTSTART;TZID=America/New_York:20260105T090000')
    expect(calendar).toContain('DTEND;TZID=America/New_York:20260105T103000')
    expect(calendar).toContain('SUMMARY:Biology')
    expect(calendar).toContain('LOCATION:Science 204')
    expect(calendar).toContain('X-WR-TIMEZONE:America/New_York')
  })

  it('expands an even-week course only on even teaching weeks', () => {
    const rows = parseCsv('Course,Day,From,To,Room,Weeks\nChemistry,2,10:00,11:00,Lab 4,even')
    const meetings = mapTimetableRows(rows, {
      course: 'Course', weekday: 'Day', start: 'From', end: 'To', room: 'Room', weeks: 'Weeks',
    })
    const events = expandSemester(meetings, {
      termStart: '2026-01-05', termEnd: '2026-01-27', teachingWeeks: 4, timeZone: 'America/New_York',
    })

    expect(events.map(({ week, date }) => [week, date])).toEqual([[2, '2026-01-13'], [4, '2026-01-27']])
  })
})
