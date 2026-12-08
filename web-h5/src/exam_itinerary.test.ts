import { describe, expect, it } from 'vitest'
import { findExamConflicts } from './exam_itinerary'
import type { ExamItineraryItem } from './api'

function exam(id: number, date: string, start: string, duration_minutes: number): ExamItineraryItem {
  return {
    id, student_id: 'demo-001', course: null, title: `考试 ${id}`, date, start,
    duration_minutes, location: '明理楼 204', notes: null, packing_items: null,
  }
}

describe('考试行程时间冲突', () => {
  it('两场考试首尾相接时不标记冲突', () => {
    const items = [exam(1, '2027-05-10', '09:00', 90), exam(2, '2027-05-10', '10:30', 60)]

    expect(findExamConflicts(items).size).toBe(0)
  })

  it('实际重叠时双方都能取得另一场考试信息', () => {
    const first = exam(1, '2027-05-10', '09:00', 120)
    const second = exam(2, '2027-05-10', '10:30', 60)
    const conflicts = findExamConflicts([first, second])

    expect(conflicts.get('1')).toEqual([second])
    expect(conflicts.get('2')).toEqual([first])
  })
})
