interface CampusCitation {
  title: string
  article: string
  text: string
}

interface CampusReply {
  answer: string
  citations: CampusCitation[]
  tool?: string | null
  data?: unknown
}

function apiBase(): string {
  const local: unknown = wx.getStorageSync('campusApiBase')
  const extension: unknown = wx.getExtConfigSync?.().campusApiBase
  const address = typeof local === 'string' && local.trim() ? local : extension
  return typeof address === 'string' ? address.trim().replace(/\/+$/, '') : ''
}

export function requestCampusReply(message: string): Promise<CampusReply | null> {
  const base = apiBase()
  if (!/^https?:\/\//i.test(base)) return Promise.resolve(null)

  return new Promise((resolve) => {
    wx.request<CampusReply>({
      url: base + '/api/chat',
      method: 'POST',
      data: { message, student_id: 'demo-001' },
      timeout: 5000,
      success: ({ data, statusCode }) => {
        if (statusCode >= 200 && statusCode < 300 && typeof data?.answer === 'string'
          && Array.isArray(data.citations)) {
          resolve(data)
        } else {
          resolve(null)
        }
      },
      fail: () => resolve(null)
    })
  })
}
