import { describe, expect, it } from 'vitest'
import { findFreeStudySlots } from './study_time_slots'
import type { CalendarOccurrence } from './semester_calendar'

function occurrence(date: string, start: string, end: string): CalendarOccurrence {
  return {
    id: `${date}-${start}`,
    course: 'Course',
    weekday: 1,
    start,
    end,
    room: 'Room 1',
    parity: null,
    date,
    week: 1,
  }
}

describe('free study time slots', () => {
  it('merges overlapping and touching occurrences before finding free intervals', () => {
    const events = [
      occurrence('2026-12-18', '10:00', '11:00'),
      occurrence('2026-12-18', '10:30', '11:30'),
      occurrence('2026-12-18', '11:30', '12:00'),
    ]

    expect(findFreeStudySlots(events, '2026-12-18', '09:00', '13:00', 0)).toEqual([
      { start: '09:00', end: '10:00', durationMinutes: 60 },
      { start: '12:00', end: '13:00', durationMinutes: 60 },
    ])
  })

  it('clips busy occurrences at the selected range boundaries and ignores other dates', () => {
    const events = [
      occurrence('2026-12-18', '08:00', '10:00'),
      occurrence('2026-12-18', '16:30', '18:00'),
      occurrence('2026-12-17', '09:00', '17:00'),
      occurrence('2026-12-18', '08:00', '09:00'),
      occurrence('2026-12-18', '17:00', '18:00'),
    ]

    expect(findFreeStudySlots(events, '2026-12-18', '09:00', '17:00', 0)).toEqual([
      { start: '10:00', end: '16:30', durationMinutes: 390 },
    ])
  })

  it('returns sorted free intervals meeting the minimum duration', () => {
    const events = [
      occurrence('2026-12-18', '10:00', '10:20'),
      occurrence('2026-12-18', '11:00', '11:45'),
    ]

    expect(findFreeStudySlots(events, '2026-12-18', '09:00', '13:00', 45)).toEqual([
      { start: '09:00', end: '10:00', durationMinutes: 60 },
      { start: '11:45', end: '13:00', durationMinutes: 75 },
    ])
  })

  it('throws a clear error for missing or invalid actual occurrence times', () => {
    const missingStart = { ...occurrence('2026-12-18', '09:00', '10:00'), start: undefined }
    const invalidEnd = occurrence('2026-12-18', '09:00', '25:00')
    const reversed = occurrence('2026-12-18', '10:00', '09:00')

    expect(() => findFreeStudySlots([missingStart as unknown as CalendarOccurrence], '2026-12-18', '08:00', '17:00', 0))
      .toThrow('Occurrence start on 2026-12-18 must be a valid 24-hour time in HH:mm format.')
    expect(() => findFreeStudySlots([invalidEnd], '2026-12-18', '08:00', '17:00', 0))
      .toThrow('Occurrence end on 2026-12-18 must be a valid 24-hour time in HH:mm format.')
    expect(() => findFreeStudySlots([reversed], '2026-12-18', '08:00', '17:00', 0))
      .toThrow('Occurrence end on 2026-12-18 must be later than its start.')
  })

  it('validates the requested date, range, and minimum duration', () => {
    expect(() => findFreeStudySlots([], '2026-02-30', '09:00', '17:00', 30)).toThrow('Date must be a valid YYYY-MM-DD calendar date.')
    expect(() => findFreeStudySlots([], '2026-12-18', '09:00', '09:00', 30)).toThrow('Range end must be later than range start.')
    expect(() => findFreeStudySlots([], '2026-12-18', '09:00', '17:00', -1)).toThrow('Minimum duration must be a non-negative whole number of minutes.')
  })
})
