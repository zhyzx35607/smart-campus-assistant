import { demoChat, demoTool, initialState, type ChatReply, type DemoState, type Fields, type ToolReply } from './demo'

const baseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '')
const storageKey = 'nebula-campus-demo-v2'
export const isOffline = !baseUrl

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
