import { describe, expect, it } from 'vitest'
import { demoChat, demoTool, initialState, overlaps, policy } from './demo'

const student_id = 'demo-001'
const schedule = 'query_course_schedule'
const classrooms = 'find_empty_classrooms'
const booking = 'book_study_room'
const lost = 'search_lost_and_found'
const post = 'post_lost_item'
const time = { date: '2026-12-07', start: '09:30', end: '10:00' }
const appointment = { ...time, action: 'book', room_id: 'R101', student_id }
const report = { student_id, action: 'post', title: '蓝色保温杯', description: '找不到保温杯。', location: '星云图书馆', kind: 'lost' }

describe('policy citations', () => {
  it.each([
    ['图书馆借书', '图书馆借阅办法'],
    ['怎么补选？', '本科生选课管理办法'],
    ['奖学金评审', '学生奖学金评审办法'],
    ['宿舍报修', '学生宿舍管理办法'],
    ['我需要缓考', '本科考试管理办法'],
    ['我要办理挂失', '校园卡管理办法'],
  ])('grounds %s in %s', (question, title) => {
    const result = policy(question)
    expect(result.citations[0].title).toBe(title)
    expect(result.citations[0].article).toMatch(/^第.*条$/)
    expect(result.answer).toContain(result.citations[0].text)
  })

  it('refuses an unsupported question', () => {
    expect(policy('火星的天气怎么样？')).toEqual({
      answer: '现有校园规章资料中没有足够依据回答这项问题。',
      citations: [],
    })
  })
})

describe('campus tools', () => {
  it('returns the demo schedule', () => expect(demoTool(schedule, { student_id }, initialState()).items).toHaveLength(5))
  it('filters schedule by weekday', () => expect(demoTool(schedule, { student_id, weekday: 1 }, initialState()).items).toHaveLength(1))
  it('filters exams', () => expect(demoTool(schedule, { student_id, kind: 'exam' }, initialState()).items?.[0].title).toBe('数据素养期末考'))
  it('keeps schedules separate', () => expect(demoTool(schedule, { student_id: 'another' }, initialState()).items).toEqual([]))
  it('reports a personal course conflict without returning rooms', () => {
    expect(demoTool(classrooms, { student_id, date: '2026-12-14', start: '09:30', end: '10:00' }, initialState()))
      .toMatchObject({ date: '2026-12-14', conflicts: [{ title: '数据素养', start: '09:00', end: '10:30' }], items: [] })
  })
  it('filters by campus, type and building and shows the available location and slot', () => {
    expect(demoTool(classrooms, {
      student_id, date: '2026-12-14', start: '10:30', end: '12:00',
      campus: '晨光校区', room_type: '阶梯教室', building: '晨光教学楼', min_capacity: 36,
    }, initialState()).items).toMatchObject([{
      id: 'light-302', name: '302', capacity: 36, location: '晨光教学楼 302', available_date: '2026-12-14',
      available_from: '10:30', available_until: '12:00',
    }])
  })
  it('filters rooms below the minimum capacity and returns no matches when none qualify', () => {
    const query = { student_id, date: '2026-12-14', start: '10:30', end: '12:00', min_capacity: 49 }
    expect(demoTool(classrooms, query, initialState()).items?.map((item) => item.id)).toEqual(['light-201'])
    expect(demoTool(classrooms, { ...query, min_capacity: 61 }, initialState()).items).toEqual([])
  })
  it('excludes rooms occupied by another student', () => {
    expect(demoTool(classrooms, {
      student_id: 'demo-003', date: '2026-12-15', start: '13:30', end: '14:30',
    }, initialState()).items?.map((item) => item.id)).toEqual(['orbit-101', 'orbit-204'])
  })
  it.each([
    { date: '2026-02-31' },
    { date: 'xyz' },
    { end: '25:00' },
    { end: '09:29' },
  ])('rejects invalid date or time %s', (changes) => {
    expect(() => demoTool(classrooms, { ...time, ...changes }, initialState())).toThrow('有效日期')
  })
  it('allows two time windows that share only an endpoint', () => expect(overlaps('09:00', '10:00', '10:00', '11:00')).toBe(false))
  it('blocks any tool outside the allowlist', () => expect(() => demoTool('constructor', {}, initialState())).toThrow('不支持'))
})

describe('booking lifecycle', () => {
  it('lists demo discussion rooms', () => expect(demoTool(booking, { action: 'list', student_id }, initialState()).rooms).toHaveLength(2))
  it('prevents two students from taking the same slot', () => {
    const state = initialState()
    demoTool(booking, appointment, state)
    expect(() => demoTool(booking, { ...appointment, student_id: 'demo-002' }, state)).toThrow('已被预约')
  })
  it('lets the next visitor book an adjacent slot', () => {
    const state = initialState()
    demoTool(booking, appointment, state)
    expect(demoTool(booking, { ...appointment, start: '10:00', end: '11:00' }, state).item?.id).toBe(2)
  })
  it('lists only current student bookings', () => {
    const state = initialState()
    demoTool(booking, appointment, state)
    expect(demoTool(booking, { action: 'list', student_id: 'demo-002' }, state).items).toEqual([])
  })
  it('prohibits another student from cancelling', () => {
    const state = initialState()
    demoTool(booking, appointment, state)
    expect(() => demoTool(booking, { action: 'cancel', booking_id: 1, student_id: 'demo-002', version: 1 }, state)).toThrow('无法取消')
  })
  it('releases the slot after cancellation and rejects stale versions', () => {
    const state = initialState()
    demoTool(booking, appointment, state)
    const cancel = { action: 'cancel', booking_id: 1, student_id, version: 1 }
    expect(demoTool(booking, cancel, state).item).toMatchObject({ status: 'cancelled', version: 2 })
    expect(() => demoTool(booking, cancel, state)).toThrow('记录已更新')
    expect(demoTool(booking, appointment, state).item?.status).toBe('booked')
  })
})

describe('lost and found lifecycle', () => {
  it('searches item descriptions and locations', () => expect(demoTool(lost, { query: '星形' }, initialState()).items?.[0].id).toBe(1))
  it('filters by status', () => expect(demoTool(lost, { status: 'resolved' }, initialState()).items).toEqual([]))
  it('posts and recommends an opposite listing', () => {
    const state = initialState()
    const result = demoTool(post, report, state)
    expect(result.item?.status).toBe('open')
    expect(result.items?.map((item) => item.id)).toEqual([1])
    expect(demoTool(lost, { query: '蓝色保温杯' }, state).items).toHaveLength(2)
  })
  it('validates report fields', () => expect(() => demoTool(post, { ...report, title: ' ' }, initialState())).toThrow('必填'))
  it('rejects listing types outside the supported set', () => expect(() => demoTool(post, { ...report, kind: 'other' }, initialState())).toThrow('类别'))
  it('allows another student to claim and the publisher to resolve', () => {
    const state = initialState()
    const claim = { action: 'claim', student_id, item_id: 1, version: 1 }
    expect(demoTool(post, claim, state).item).toMatchObject({ status: 'claimed', claimant_id: student_id, version: 2 })
    expect(() => demoTool(post, claim, state)).toThrow('记录已更新')
    expect(() => demoTool(post, { ...claim, action: 'resolve', version: 2 }, state)).toThrow('不支持')
    expect(demoTool(post, { ...claim, action: 'resolve', student_id: 'demo-002', version: 2 }, state).item?.status).toBe('resolved')
  })
  it('rejects self-claims', () => {
    expect(() => demoTool(post, { action: 'claim', student_id: 'demo-002', item_id: 1, version: 1 }, initialState())).toThrow('不支持')
  })
})

describe('chat routing', () => {
  it('runs schedule reads with the requested weekday', () => {
    expect(demoChat('星期一的课表', student_id, initialState()).data?.items).toHaveLength(1)
  })
  it('explains where to enter missing classroom search details', () => {
    expect(demoChat('哪里有空教室', student_id, initialState()).answer).toContain('教学楼')
  })
  it('explains how to book without writing data from chat', () => {
    const state = initialState()
    expect(demoChat('怎么预约研讨间？', student_id, state).answer).toContain('时段')
    expect(state.bookings).toEqual([])
  })
  it('finds open reports', () => {
    expect(demoChat('失物招领', student_id, initialState()).data?.items).toHaveLength(2)
  })
})
