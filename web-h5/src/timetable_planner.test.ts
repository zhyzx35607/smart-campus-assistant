import { describe, expect, it } from 'vitest'
import { exportCalendar, findStudySuggestions, overlappingClasses, parseTimetableCsv } from './timetable_planner'

const classes = [
  { id: 'a', weekday: 1, start: '09:00', end: '10:30', room: 'A101', course: 'Calculus' },
  { id: 'b', weekday: 1, start: '13:00', end: '14:30', room: 'B201', course: 'Writing' },
]

describe('study planner', () => {
  it('imports the documented CSV and handles quoted commas', () => {
    expect(parseTimetableCsv('\uFEFFweekday,start,end,room,course\n1,09:00,10:30,A101,"Calculus, I"')).toMatchObject([
      { weekday: 1, start: '09:00', end: '10:30', room: 'A101', course: 'Calculus, I' },
    ])
  })

  it('flags overlaps while allowing intervals that only touch', () => {
    const adjacent = [
      { ...classes[0], end: '10:00' },
      { ...classes[1], start: '10:00', end: '11:00' },
    ]
    expect(overlappingClasses(adjacent)).toEqual([])
    expect(overlappingClasses([{ ...classes[0], end: '10:30' }, { ...classes[1], start: '10:00' }])).toHaveLength(1)
  })

  it('suggests 90-minute gaps within the selected week and preferred hours', () => {
    expect(findStudySuggestions(classes, [], '2026-07-06', 90, '09:00', '18:00').slice(0, 2)).toEqual([
      { date: '2026-07-06', weekday: 1, start: '10:30', end: '12:00' },
      { date: '2026-07-06', weekday: 1, start: '14:30', end: '16:00' },
    ])
  })

  it('exports class and study events at the correct timezone-adjusted instants', () => {
    const calendar = exportCalendar({
      classes,
      sessions: [{ id: 'study-1', date: '2026-07-06', start: '10:30', end: '12:00', title: 'Study' }],
    }, '2026-07-06', 'America/New_York')
    expect(calendar).toContain('DTSTART:20260706T130000Z')
    expect(calendar).toContain('DTEND:20260706T143000Z')
    expect(calendar).toContain('SUMMARY:Calculus')
    expect(calendar).toContain('SUMMARY:Study')
    expect(calendar.match(/BEGIN:VEVENT/g)).toHaveLength(3)
    expect(calendar).toContain('UID:a-2026-07-06@smart-campus-assistant')
    expect(calendar).toContain('\r\n')

    const winterCalendar = exportCalendar({ classes, sessions: [] }, '2026-01-05', 'America/New_York')
    expect(winterCalendar).toContain('DTSTART:20260105T140000Z')
  })
})
