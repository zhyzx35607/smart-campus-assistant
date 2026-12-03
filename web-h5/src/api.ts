import { demoChat, demoTool, initialState, type ChatReply, type DemoState, type Fields, type ToolReply } from './demo'

const baseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '')
const storageKey = 'nebula-campus-demo-v2'
export const isOffline = !baseUrl

export interface TextbookReservation {
  id?: number
  reservation_id?: number
  listing_id: number
  seller_id?: string
  buyer_id?: string
  status?: 'active' | 'reserved' | 'cancelled' | 'released' | 'completed'
  reservation_status?: 'active' | 'reserved' | 'cancelled' | 'released' | 'completed'
  created_at?: string
  reserved_at?: string
  completed_at?: string | null
  handover_summary?: string | null
}

export interface Textbook {
  id: number
  seller_id: string
  title: string
  course_code: string
  isbn?: string | null
  condition: string
  price: number
  pickup_area: string
  cover_image?: string | null
  status: 'available' | 'reserved' | 'sold'
  reservation_id?: number | null
  buyer_id?: string | null
  reservation_status?: TextbookReservation['status'] | null
  active_reservation?: TextbookReservation | null
  handover?: TextbookReservation | null
  handover_summary?: string | null
  reservation?: TextbookReservation | null
}

export interface TextbookReservationView extends TextbookReservation {
  listing?: Textbook
  item?: Textbook
  title?: string
  course_code?: string
  price?: number
  pickup_area?: string
  reservation_id?: number
  reservation_status?: TextbookReservation['status']
  listing_status?: Textbook['status']
  completed_at?: string | null
  handover_summary?: string | null
}

function loadState(): DemoState {
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw) {
      const state = JSON.parse(raw)
      if (Array.isArray(state.bookings) && Array.isArray(state.lostItems)) return state
    }
  } catch {
    // Storage can be unavailable in a private browser session.
  }
  return initialState()
}

let state = loadState()

async function request<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(baseUrl + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
}

export async function textbookRequest<T>(path: string, method: 'GET' | 'POST' = 'GET', payload?: unknown): Promise<T> {
  if (isOffline) throw Error('教材交换需要连接校园服务。请配置 VITE_API_BASE_URL 后重试。')
  const response = await fetch(baseUrl + '/api/textbooks' + path, {
    method,
    headers: method === 'POST' ? { 'Content-Type': 'application/json' } : undefined,
    body: method === 'POST' ? JSON.stringify(payload ?? {}) : undefined,
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
}

export async function chat(message: string, student_id: string): Promise<ChatReply> {
  if (isOffline) return demoChat(message, student_id, state)
  return request('/api/chat', { message, student_id })
}

export async function tool(name: string, fields: Fields): Promise<ToolReply> {
  if (!isOffline) return request('/api/tools/' + name, fields)
  const mutates = (name === 'book_study_room' && fields.action !== 'list') || name === 'post_lost_item'
  if (!mutates) {
    return demoTool(name, fields, state)
  }
  const runMutation = () => {
    try {
      if (localStorage.getItem(storageKey) !== null) state = loadState()
    } catch {
      // Continue using the in-memory demo state.
    }
    const result = demoTool(name, fields, state)
    try {
      localStorage.setItem(storageKey, JSON.stringify(state))
    } catch {
      // The current session still retains the demo changes.
    }
    return result
  }
  return navigator.locks ? navigator.locks.request(storageKey, runMutation) : runMutation()
}
