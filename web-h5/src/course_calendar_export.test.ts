// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'

const apiBaseUrl = 'https://campus.example.test'

async function loadApi() {
  vi.stubEnv('VITE_API_BASE_URL', apiBaseUrl)
  vi.resetModules()
  return import('./api')
}

describe('按周导出课程日历 API', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    vi.resetModules()
  })

  it('以 GET 请求发送学生和周次参数，并返回 ICS 文本', async () => {
    const icsText = 'BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR'
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      text: vi.fn().mockResolvedValue(icsText),
    })
    vi.stubGlobal('fetch', fetchMock)
    const { getCourseCalendarWeek } = await loadApi()

    await expect(getCourseCalendarWeek('student 42&', 7)).resolves.toBe(icsText)

    expect(fetchMock).toHaveBeenCalledOnce()
    const [requestUrl, requestInit] = fetchMock.mock.calls[0]
    const url = new URL(String(requestUrl))
    expect(url.origin).toBe(apiBaseUrl)
    expect(url.pathname).toBe('/api/course-calendar/export')
    expect(Object.fromEntries(url.searchParams.entries())).toEqual({
      student_id: 'student 42&',
      week: '7',
    })
    expect(requestInit?.method ?? 'GET').toBe('GET')
  })

  it('将 API 错误响应中的 detail 透传为异常消息', async () => {
    const detail = '所选周次超出当前学期范围。'
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: vi.fn().mockResolvedValue({ detail }),
    })
    vi.stubGlobal('fetch', fetchMock)
    const { getCourseCalendarWeek } = await loadApi()

    await expect(getCourseCalendarWeek('student-42', 99)).rejects.toThrow(detail)
  })
})
