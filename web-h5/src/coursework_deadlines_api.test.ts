// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createCoursework, exportCourseworkCalendar, listCoursework, setCourseworkCompletion } from './api'

describe('课程作业本地截止分组', () => {
  afterEach(() => {
    vi.useRealTimers()
    localStorage.clear()
  })

  it('截止时间恰好等于当前时刻时归入已逾期', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2027-04-28T09:00:00.000Z'))
    const dueAt = new Date().toISOString()

    await createCoursework({
      student_id: 'coursework-test', course: '测试课程', title: '截止边界', due_at: dueAt,
    })
    const { items } = await listCoursework('coursework-test')

    expect(items[0].due_group).toBe('overdue')
  })

  it('离线导出只包含所选的本人未完成作业及其课程和截止时间', async () => {
    const studentId = 'coursework-export-owner'
    const selected = await createCoursework({
      student_id: studentId, course: '数据素养', title: '数据报告', due_at: '2030-04-30T12:00:00.000Z',
    })
    const unselected = await createCoursework({
      student_id: studentId, course: '数据素养', title: '未选择的作业', due_at: '2030-05-01T12:00:00.000Z',
    })
    const completed = await createCoursework({
      student_id: studentId, course: '数据素养', title: '已完成的作业', due_at: '2030-05-02T12:00:00.000Z',
    })
    const anotherStudent = await createCoursework({
      student_id: 'coursework-export-other', course: '数据素养', title: '他人的作业', due_at: '2030-05-03T12:00:00.000Z',
    })
    await setCourseworkCompletion(completed.item.id, studentId, true)

    const calendar = await exportCourseworkCalendar(studentId, '', [
      selected.item.id, completed.item.id, anotherStudent.item.id,
    ])
    const content = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result))
      reader.onerror = () => reject(reader.error)
      reader.readAsText(calendar)
    })

    expect(calendar.type).toContain('text/calendar')
    expect(content.match(/BEGIN:VEVENT/g)).toHaveLength(1)
    expect(content).toContain('SUMMARY:作业截止：数据报告')
    expect(content).toContain('DESCRIPTION:课程：数据素养')
    expect(content).toContain('DTSTART:20300430T120000Z')
    expect(content).not.toContain('未选择的作业')
    expect(content).not.toContain('已完成的作业')
    expect(content).not.toContain('他人的作业')
  })
})
