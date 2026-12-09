// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createCoursework, listCoursework } from './api'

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
})
