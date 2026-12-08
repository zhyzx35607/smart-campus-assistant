import { describe, expect, it } from 'vitest'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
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

  it('imports the original semester sample with named weekdays and odd/even weeks', async () => {
    const source = await readFile(resolve(process.cwd(), '../smart_campus_assistant/class_timetable/sample_timetable.csv'), 'utf8')
    const rows = parseCsv(source)
    const mapping = {
      course: 'Course', weekday: 'Weekday', start: 'Start', end: 'End', room: 'Room', weeks: 'Teaching Weeks',
      teacher: 'Teacher', detailsUrl: 'Details URL', meetingId: 'Meeting ID',
    }
    const meetings = mapTimetableRows(rows, mapping)
    const reordered = mapTimetableRows([rows[0], ...rows.slice(1).reverse()], mapping)
    expect(Object.fromEntries(meetings.map(({ course, id }) => [course, id])))
      .toEqual(Object.fromEntries(reordered.map(({ course, id }) => [course, id])))
    const events = expandSemester(meetings, {
      termStart: '2026-09-07', termEnd: '2026-12-18', teachingWeeks: 16, timeZone: 'Asia/Shanghai',
    })

    expect(meetings.map(({ course, weekday, parity, teacher, detailsUrl }) => [course, weekday, parity, teacher, detailsUrl])).toEqual([
      ['程序设计导论', 1, null, '李老师', 'https://courses.nebula.example/cs101'],
      ['微积分II', 1, null, '王老师', 'https://courses.nebula.example/math201'],
      ['数据结构实验', 3, 'odd', '陈老师', 'https://courses.nebula.example/cs202'],
      ['物理研讨', 4, 'even', '刘老师', 'https://courses.nebula.example/phys110'],
      ['学术写作', 5, null, '张老师', 'https://courses.nebula.example/writing100'],
      ['新生实验室说明会', 1, null, '赵老师', 'https://courses.nebula.example/orientation'],
    ])
    expect(events.filter(({ course }) => course === '数据结构实验').map(({ week, date }) => [week, date])).toEqual([
      [1, '2026-09-09'], [3, '2026-09-23'], [5, '2026-10-07'], [7, '2026-10-21'],
      [9, '2026-11-04'], [11, '2026-11-18'], [13, '2026-12-02'], [15, '2026-12-16'],
    ])
    expect(events.filter(({ course }) => course === '物理研讨').map(({ week, date }) => [week, date])).toEqual([
      [2, '2026-09-17'], [4, '2026-10-01'], [6, '2026-10-15'], [8, '2026-10-29'],
      [10, '2026-11-12'], [12, '2026-11-26'], [14, '2026-12-10'],
    ])
    expect(events.filter(({ course }) => course === '新生实验室说明会').map(({ week, date }) => [week, date])).toEqual([[3, '2026-09-21']])
  })

  it('exports Chinese teacher and course details URL and keeps each event identifier stable', () => {
    const [event] = expandSemester([{
      id: 'meeting-1', course: '中文课程', weekday: 1, start: '09:00', end: '10:30', room: '北楼204',
      teacher: '李老师', detailsUrl: 'https://courses.example.edu/中文课程', weeks: null,
    }], { termStart: '2026-01-05', termEnd: '2026-01-05', teachingWeeks: 1, timeZone: 'Asia/Shanghai' })
    const options = { termStart: '2026-01-05', termEnd: '2026-01-05', teachingWeeks: 1, timeZone: 'Asia/Shanghai' }
    const firstExport = exportSemesterCalendar([event], options)
    const secondExport = exportSemesterCalendar([event], options)
    const allExport = exportSemesterCalendar([event, { ...event, id: 'another-course', course: '另一门课程' }], options)

    expect(firstExport).toContain('SUMMARY:中文课程')
    expect(firstExport).toContain('LOCATION:北楼204')
    expect(firstExport).toContain('DESCRIPTION:教师：李老师')
    expect(firstExport).toContain('URL:https://courses.example.edu/%E4%B8%AD%E6%96%87%E8%AF%BE%E7%A8%8B')
    expect(firstExport.match(/^UID:.+$/gm)).toEqual(secondExport.match(/^UID:.+$/gm))
    expect(firstExport.match(/^UID:.+$/gm)).toEqual(allExport.match(/^UID:.+$/gm)?.slice(0, 1))
  })

  it('derives an order-independent identifier when an imported CSV has no course ID column', () => {
    const first = parseCsv('Course,Day,From,To,Room\n课程甲,1,09:00,10:00,北楼204\n课程乙,2,11:00,12:00,西楼102')
    const reversed = [first[0], ...first.slice(1).reverse()]
    const mapping = { course: 'Course', weekday: 'Day', start: 'From', end: 'To', room: 'Room', weeks: '' }
    const firstIds = mapTimetableRows(first, mapping).map(({ course, id }) => [course, id])
    const reversedIds = mapTimetableRows(reversed, mapping).map(({ course, id }) => [course, id]).reverse()
    expect(firstIds).toEqual(reversedIds)
  })
})
