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

export interface RoomFinderQuery {
  studentId: string
  date: string
  start: string
  end: string
  campus?: string
  roomType?: string
  minCapacity?: number
}

export interface AvailableRoom {
  id: string | number
  name: string
  building: string
  capacity: number
  campus: string
  room_type: string
  location: string
  available_from: string
  available_until: string
}

export interface RoomFinderConflict {
  title: string
  start: string
  end: string
}

export interface RoomFinderReply {
  date: string
  start: string
  end: string
  conflicts: RoomFinderConflict[]
  items: AvailableRoom[]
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

export function requestRoomFinder(query: RoomFinderQuery): Promise<RoomFinderReply | null> {
  const base = apiBase()
  if (!/^https?:\/\//i.test(base)) return Promise.resolve(null)

  const params = [
    ['student_id', query.studentId],
    ['date', query.date],
    ['start', query.start],
    ['end', query.end],
    ...(query.campus ? [['campus', query.campus]] : []),
    ...(query.roomType ? [['room_type', query.roomType]] : []),
    ...(query.minCapacity !== undefined ? [['min_capacity', String(query.minCapacity)]] : []),
  ].map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`).join('&')

  return new Promise((resolve) => {
    wx.request<RoomFinderReply>({
      url: `${base}/api/room-finder?${params}`,
      method: 'GET',
      timeout: 8000,
      success: ({ data, statusCode }) => {
        if (statusCode >= 200 && statusCode < 300
          && Array.isArray(data?.items) && Array.isArray(data?.conflicts)) {
          resolve(data)
        } else {
          resolve(null)
        }
      },
      fail: () => resolve(null)
    })
  })
}
