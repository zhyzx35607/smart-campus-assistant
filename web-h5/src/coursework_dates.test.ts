import { describe, expect, it } from 'vitest'
import { courseworkWeekDateKeys, offsetCourseworkDateKey } from './coursework_dates'

describe('课程作业周视图日期', () => {
  it('以本地时区的周一作为一周起点', () => {
    expect(courseworkWeekDateKeys(new Date('2026-12-16T18:30:00.000Z'), 'America/Los_Angeles')).toEqual([
      '2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18', '2026-12-19', '2026-12-20',
    ])
  })

  it('按浏览器时区确定当前日和周', () => {
    const now = new Date('2027-05-03T00:30:00.000Z')

    expect(courseworkWeekDateKeys(now, 'America/Los_Angeles')).toEqual([
      '2027-04-26', '2027-04-27', '2027-04-28', '2027-04-29', '2027-04-30', '2027-05-01', '2027-05-02',
    ])
    expect(courseworkWeekDateKeys(now, 'Asia/Shanghai')).toEqual([
      '2027-05-03', '2027-05-04', '2027-05-05', '2027-05-06', '2027-05-07', '2027-05-08', '2027-05-09',
    ])
  })

  it('移动周视图日期时正确跨越年末', () => {
    expect(offsetCourseworkDateKey('2026-12-31', 1)).toBe('2027-01-01')
  })
})
