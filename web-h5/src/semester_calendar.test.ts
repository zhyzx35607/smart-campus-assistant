import { describe, expect, it } from 'vitest'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import {
  expandSemester, exportSemesterCalendar, exportStudyGapPlansCalendar, mapTimetableRows, parseCsv, parseWeeks,
} from './semester_calendar'

describe('semester class calendar', () => {
  it('maps CSV columns and expands selected teaching weeks within term boundaries', () => {
    const rows = parseCsv('Course Name,Day,From,To,Classroom,Teaching Weeks\nBiology,1,09:00,10:00,Science 204,"1,3"\nStudio,2,13:00,14:00,Arts 12,')
    const meetings = mapTimetableRows(rows, {
      course: 'Course Name', weekday: 'Day', start: 'From', end: 'To', room: 'Classroom', weeks: 'Teaching Weeks',
    }, '每周')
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
    expect(calendar).toContain('X-WR-CALNAME:学期课表')
    expect(calendar).toContain('LOCATION:Science 204')
    expect(calendar).toContain('X-WR-TIMEZONE:America/New_York')
  })

  it('exports every study-gap plan with stable UIDs and escaped task text', () => {
    const plans = [
      { id: 17, task: '论文,复习;计划\\检查\n续行', date: '2020-01-02', start: '09:15', end: '10:00' },
      { id: 28, task: '未来计划', date: '2035-12-31', start: '18:00', end: '19:30' },
    ]
    const calendar = exportStudyGapPlansCalendar(plans, 'Asia/Shanghai')

    expect(calendar.match(/BEGIN:VEVENT/g)).toHaveLength(2)
    expect(calendar).toContain('UID:study-gap-plan-17@smart-campus-assistant')
    expect(calendar).toContain('UID:study-gap-plan-28@smart-campus-assistant')
    expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:20200102T091500')
    expect(calendar).toContain('DTEND;TZID=Asia/Shanghai:20351231T193000')
    expect(calendar).toContain('SUMMARY:论文\\,复习\\;计划\\\\检查\\n续行')
    expect(calendar).toContain('TZID:Asia/Shanghai')
    expect(calendar).toContain('X-WR-TIMEZONE:Asia/Shanghai')
    expect(calendar).not.toMatch(/\r\nLOCATION:/)
    expect(calendar).not.toMatch(/\r\nDESCRIPTION:/)
    expect(exportStudyGapPlansCalendar([...plans].reverse(), 'Asia/Shanghai'))
      .toContain('UID:study-gap-plan-17@smart-campus-assistant')
  })

  it('preserves offsets between sparsely sampled study-plan years', () => {
    const calendar = exportStudyGapPlansCalendar([
      { id: 1, task: '旧计划', date: '2010-01-02', start: '09:00', end: '10:00' },
      { id: 2, task: '新计划', date: '2026-01-02', start: '09:00', end: '10:00' },
    ], 'Europe/Moscow')

    expect(calendar).toContain('DTSTART;TZID=Europe/Moscow:20100102T090000')
    expect(calendar).toContain('DTSTART;TZID=Europe/Moscow:20260102T090000')
    expect(calendar).toContain([
      'BEGIN:STANDARD',
      'DTSTART:20250101T040000',
      'TZOFFSETFROM:+0400',
      'TZOFFSETTO:+0300',
      'TZNAME:GMT+3',
      'END:STANDARD',
    ].join('\r\n'))
  })

  it('exports study plans in years before 0100 with four-digit timezone dates', () => {
    const calendar = exportStudyGapPlansCalendar([
      { id: 3, task: '早期计划', date: '0001-01-02', start: '09:00', end: '10:00' },
    ], 'Asia/Shanghai')

    expect(calendar).toContain('DTSTART;TZID=Asia/Shanghai:00010102T090000')
    expect(calendar).toContain('DTSTART:00010101T080543')
    expect(calendar).toContain('TZOFFSETFROM:+080543')
    expect(calendar).not.toContain('1901')
  })

  it('folds long UTF-8 study-gap task lines and supports an empty calendar', () => {
    const task = '复习'.repeat(40)
    const calendar = exportStudyGapPlansCalendar([
      { id: 9, task, date: '2026-02-03', start: '08:00', end: '09:00' },
    ], 'America/New_York')
    const summaryLines = calendar.split('\r\n').filter((line) => line.startsWith('SUMMARY:') || line.startsWith(' '))

    expect(summaryLines.length).toBeGreaterThan(1)
    expect(summaryLines.every((line) => new TextEncoder().encode(line).length <= 75)).toBe(true)
    expect(calendar).toContain('BEGIN:DAYLIGHT')
    expect(calendar).toContain('TZOFFSETFROM:-0500')
    expect(exportStudyGapPlansCalendar([], 'America/New_York')).toContain('END:VCALENDAR')
    expect(exportStudyGapPlansCalendar([], 'America/New_York')).not.toContain('BEGIN:VEVENT')
  })

  it('rejects invalid study-gap dates, times, and timezones', () => {
    const plan = { id: 9, task: 'Review', date: '2026-02-03', start: '08:00', end: '09:00' }

    expect(() => exportStudyGapPlansCalendar([{ ...plan, date: '2026-02-30' }], 'America/New_York')).toThrow('日期无效')
    expect(() => exportStudyGapPlansCalendar([{ ...plan, end: '08:00' }], 'America/New_York')).toThrow('时间无效')
    expect(() => exportStudyGapPlansCalendar([plan], 'Mars/Olympus')).toThrow('时区')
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

  it('requires an explicit selection for blank teaching weeks', () => {
    const rows = parseCsv('Course,Day,From,To,Room,Weeks\nBiology,1,09:00,10:00,Science 204,')
    const mapping = {
      course: 'Course', weekday: 'Day', start: 'From', end: 'To', room: 'Room', weeks: 'Weeks',
    }

    expect(() => mapTimetableRows(rows, mapping)).toThrow('第 2 行缺少教学周')
    expect(mapTimetableRows(rows, mapping, '每周').map(({ weeks, parity }) => [weeks, parity])).toEqual([[null, null]])
  })

  it('parses explicit weekly, odd/even, and specified-week selections', () => {
    expect(parseWeeks('每周')).toEqual({ weeks: null, parity: null })
    expect(parseWeeks('单周')).toEqual({ weeks: null, parity: 'odd' })
    expect(parseWeeks('双周')).toEqual({ weeks: null, parity: 'even' })
    expect(parseWeeks('1-3,5')).toEqual({ weeks: [1, 2, 3, 5], parity: null })
    expect(() => parseWeeks('')).toThrow('缺少教学周')
  })

  it('imports the original semester sample with named weekdays and odd/even weeks', async () => {
    const source = await readFile(resolve(process.cwd(), '../smart_campus_assistant/class_timetable/sample_timetable.csv'), 'utf8')
    const meetings = mapTimetableRows(parseCsv(source), {
      course: 'Course', weekday: 'Weekday', start: 'Start', end: 'End', room: 'Room', weeks: 'Teaching Weeks',
    }, '每周')
    const events = expandSemester(meetings, {
      termStart: '2026-09-07', termEnd: '2026-12-18', teachingWeeks: 16, timeZone: 'Asia/Shanghai',
    })

    expect(meetings.map(({ course, weekday, parity }) => [course, weekday, parity])).toEqual([
      ['Introduction to Computing', 1, null],
      ['Calculus II', 1, null],
      ['Data Structures Lab', 3, 'odd'],
      ['Physics Seminar', 4, 'even'],
      ['Academic Writing', 5, null],
    ])
    expect(events.filter(({ course }) => course === 'Data Structures Lab').map(({ week, date }) => [week, date])).toEqual([
      [1, '2026-09-09'], [3, '2026-09-23'], [5, '2026-10-07'], [7, '2026-10-21'],
      [9, '2026-11-04'], [11, '2026-11-18'], [13, '2026-12-02'], [15, '2026-12-16'],
    ])
    expect(events.filter(({ course }) => course === 'Physics Seminar').map(({ week, date }) => [week, date])).toEqual([
      [2, '2026-09-17'], [4, '2026-10-01'], [6, '2026-10-15'], [8, '2026-10-29'],
      [10, '2026-11-12'], [12, '2026-11-26'], [14, '2026-12-10'],
    ])
  })
})
