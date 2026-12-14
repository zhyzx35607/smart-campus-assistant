import { describe, expect, it } from 'vitest'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import {
  exportDeadlinesCalendar, filterAssignments, parseAssignmentCsv, validDateTime,
  type Assignment,
} from './assignment_planner'

describe('coursework deadlines', () => {
  it('loads the fictional coursework example file', async () => {
    const csv = await readFile(resolve(process.cwd(), '../examples/assignments/coursework.csv'), 'utf8')
    const items = parseAssignmentCsv(csv)
    expect(items.map(({ title, course, kind, steps }) => ({ title, course, kind, steps: steps?.length }))).toEqual([
      { title: '媒介观察短文', course: '数字媒介与社会', kind: 'assignment', steps: 3 },
      { title: '期中复习', course: '计算思维', kind: 'exam', steps: 2 },
      { title: '编程实验', course: '计算思维', kind: 'assignment', steps: 3 },
    ])
  })

  it('validates a local due time and imports optional course details and checklist steps', () => {
    expect(validDateTime('2030-06-01T17:30')).toBe(true)
    expect(validDateTime('2030-02-30T17:30')).toBe(false)
    expect(validDateTime('2030-06-01T25:30')).toBe(false)

    const [item] = parseAssignmentCsv(
      'title,deadline,estimated_minutes,course,course_id,due_at,type,priority,notes,steps\n'
      + 'Lab report,2030-06-01,120,Ecology,BIO-110,2030-06-01T17:30,assignment,4,Read the rubric,"outline|analyze data|edit"',
    )
    expect(item).toMatchObject({
      title: 'Lab report', deadline: '2030-06-01', estimatedMinutes: 120, course: 'Ecology',
      courseId: 'BIO-110', dueAt: '2030-06-01T17:30', kind: 'assignment', priority: 4,
      notes: 'Read the rubric', completed: false,
    })
    expect(item.steps?.map(({ text, completed }) => ({ text, completed }))).toEqual([
      { text: 'outline', completed: false }, { text: 'analyze data', completed: false }, { text: 'edit', completed: false },
    ])
  })

  it('keeps missing-deadline CSV items visible without inventing a date', () => {
    const [item] = parseAssignmentCsv('title,deadline,estimated_minutes\nDraft outline,,45')
    expect(item.deadline).toBe('')
    expect(item.dueAt).toBeUndefined()
    expect(filterAssignments([item], 'upcoming', new Date(2030, 5, 1, 12))).toEqual([item])
    expect(filterAssignments([item], 'overdue', new Date(2030, 5, 1, 12))).toEqual([])
    expect(() => exportDeadlinesCalendar([item])).toThrow('截止日期无效')
  })

  it('rejects missing or invalid deadlines during calendar export, including timed entries', () => {
    const missingDeadline: Assignment = {
      id: 'missing', title: 'Unscheduled work', deadline: '', dueAt: '2030-06-01T13:00',
      estimatedMinutes: 60, completedMinutes: 0,
    }
    const invalidDeadline: Assignment = {
      id: 'invalid', title: 'Invalid work', deadline: '2030-02-30', dueAt: '2030-06-01T13:00',
      estimatedMinutes: 60, completedMinutes: 0,
    }
    expect(() => exportDeadlinesCalendar([missingDeadline])).toThrow('截止日期无效')
    expect(() => exportDeadlinesCalendar([invalidDeadline])).toThrow('截止日期无效')
  })

  it('filters upcoming, overdue, and completed work by its local due time', () => {
    const make = (id: string, dueAt: string, completed = false, priority = 3): Assignment => ({
      id, title: `Work ${id}`, deadline: dueAt.slice(0, 10), dueAt,
      estimatedMinutes: 60, completedMinutes: 0, completed, priority,
    })
    const items = [
      make('later', '2030-06-01T13:00', false, 1), make('urgent', '2030-06-01T13:00', false, 5),
      make('late', '2030-06-01T11:00'),
      make('done', '2030-06-01T09:00', true),
    ]
    const now = new Date(2030, 5, 1, 12)
    expect(filterAssignments(items, 'upcoming', now).map(({ id }) => id)).toEqual(['urgent', 'later'])
    expect(filterAssignments(items, 'overdue', now).map(({ id }) => id)).toEqual(['late'])
    expect(filterAssignments(items, 'completed', now).map(({ id }) => id)).toEqual(['done'])
  })

  it('exports only selected deadlines with the entered local wall time', () => {
    const timed: Assignment = {
      id: 'coursework-1', title: 'Lab report', course: 'Ecology', notes: 'Bring the data sheet',
      deadline: '2030-06-01', dueAt: '2030-06-01T13:00', estimatedMinutes: 60, completedMinutes: 0,
    }
    const allDay: Assignment = {
      id: 'coursework-2', title: 'Reading', deadline: '2030-06-02', estimatedMinutes: 30, completedMinutes: 0,
    }
    const calendar = exportDeadlinesCalendar([timed, allDay], [timed.id, allDay.id])
    expect(calendar.match(/BEGIN:VEVENT/g)).toHaveLength(2)
    expect(calendar).toContain('SUMMARY:作业截止：Lab report')
    expect(calendar).toContain('DESCRIPTION:课程：Ecology\\nBring the data sheet')
    expect(calendar).toContain('DTSTART;VALUE=DATE:20300602\r\nDTEND;VALUE=DATE:20300603')

    const encoded = calendar.match(/DTSTART:(\d{8}T\d{6}Z)/)?.[1]
    expect(encoded).toBeTruthy()
    const eventStart = new Date(`${encoded!.slice(0, 4)}-${encoded!.slice(4, 6)}-${encoded!.slice(6, 8)}T${encoded!.slice(9, 11)}:${encoded!.slice(11, 13)}:${encoded!.slice(13, 15)}Z`)
    expect(eventStart.getTime()).toBe(new Date(2030, 5, 1, 13).getTime())
    expect(exportDeadlinesCalendar([timed], []).match(/BEGIN:VEVENT/g)).toBeNull()
  })
})
