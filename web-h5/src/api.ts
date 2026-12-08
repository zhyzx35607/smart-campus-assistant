import {
  demoChat, demoCompleteLostFoundHandoff, demoCreateLostFoundClaim, demoCreateLostFoundItem,
  demoDecideLostFoundClaim, demoListLostFoundItems, demoTool, initialState,
  demoCreateStudySession, demoJoinStudySession, demoLeaveStudySession, demoListStudySessions,
  type ChatReply, type DemoState, type Fields, type ToolReply,
} from './demo'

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

export interface StudySession {
  id: number
  student_id: string
  course: string
  starts_at: string
  location: string
  capacity: number
  note?: string | null
  participant_count: number
  joined_by_me: boolean
  status: 'open' | 'full'
}

export interface ExamStudyTask {
  id: number
  chapter: string
  title: string
  part: number
  parts: number
  estimated_minutes: number
  scheduled_date: string | null
  completed: boolean
  completed_at: string | null
}

export interface ExamStudyPlan {
  id: number
  student_id: string
  course: string
  exam_date: string
  weekly_availability: number[]
  tasks: ExamStudyTask[]
  days: { date: string; available_minutes: number; planned_minutes: number }[]
  shortfall_minutes: number
}

export interface ExamStudyPlanInput {
  student_id: string
  course: string
  exam_date: string
  weekly_availability: number[]
  chapters: { name: string; estimated_minutes: number }[]
}

export async function listStudySessions(student_id: string, query = ''): Promise<{ items: StudySession[] }> {
  if (isOffline) return demoListStudySessions(student_id, query, state)
  const params = new URLSearchParams({ student_id })
  if (query.trim()) params.set('query', query.trim())
  return read<{ items: StudySession[] }>(`/api/study-groups?${params}`)
}

export async function createStudySession(fields: Fields): Promise<{ item: StudySession }> {
  if (isOffline) return saveDemo(() => demoCreateStudySession(fields, state))
  return request<{ item: StudySession }>('/api/study-groups', fields)
}

export async function joinStudySession(id: number, student_id: string): Promise<{ item: StudySession }> {
  if (isOffline) return saveDemo(() => demoJoinStudySession(id, student_id, state))
  return request<{ item: StudySession }>(`/api/study-groups/${id}/members`, { student_id })
}

export async function leaveStudySession(id: number, student_id: string): Promise<{ item: StudySession }> {
  if (isOffline) return saveDemo(() => demoLeaveStudySession(id, student_id, state))
  return request<{ item: StudySession }>(`/api/study-groups/${id}/leave`, { student_id })
}

function loadState(): DemoState {
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw) {
      const state = JSON.parse(raw) as Partial<DemoState>
      if (Array.isArray(state.bookings) && Array.isArray(state.lostItems)) {
        return {
          ...initialState(), ...state,
          lostClaims: Array.isArray(state.lostClaims) ? state.lostClaims : [],
          studySessions: Array.isArray(state.studySessions) ? state.studySessions : [],
        }
      }
    }
  } catch {
    // Storage can be unavailable in a private browser session.
  }
  return initialState()
}

let state = loadState()

async function request<T>(path: string, payload: unknown, method: 'POST' | 'PATCH' = 'POST'): Promise<T> {
  const response = await fetch(baseUrl + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
}

async function remove<T>(path: string): Promise<T> {
  const response = await fetch(baseUrl + path, { method: 'DELETE' })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
}

async function read<T>(path: string): Promise<T> {
  const response = await fetch(baseUrl + path)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
}

export async function listExamStudyPlans(student_id: string): Promise<{ items: ExamStudyPlan[] }> {
  const params = new URLSearchParams({ student_id })
  return read(`/api/exam-study-plans?${params}`)
}

export async function createExamStudyPlan(fields: ExamStudyPlanInput): Promise<{ item: ExamStudyPlan }> {
  return request('/api/exam-study-plans', fields)
}

export async function rescheduleExamStudyPlan(planId: number, student_id: string): Promise<{ item: ExamStudyPlan }> {
  return request(`/api/exam-study-plans/${planId}/reschedule`, { student_id })
}

export async function updateExamStudyPlanAvailability(
  planId: number, student_id: string, weekly_availability: number[],
): Promise<{ item: ExamStudyPlan }> {
  return request(`/api/exam-study-plans/${planId}`, { student_id, weekly_availability }, 'PATCH')
}

export async function setExamStudyTaskCompletion(
  planId: number, taskId: number, student_id: string, completed: boolean,
): Promise<{ item: ExamStudyPlan }> {
  return request(`/api/exam-study-plans/${planId}/tasks/${taskId}`, { student_id, completed }, 'PATCH')
}

export async function moveExamStudyTask(
  planId: number, taskId: number, student_id: string, scheduled_date: string,
): Promise<{ item: ExamStudyPlan }> {
  return request(`/api/exam-study-plans/${planId}/tasks/${taskId}/date`, { student_id, scheduled_date }, 'PATCH')
}

export async function removeExamStudyTask(
  planId: number, taskId: number, student_id: string,
): Promise<{ item: ExamStudyPlan }> {
  const params = new URLSearchParams({ student_id })
  return remove(`/api/exam-study-plans/${planId}/tasks/${taskId}?${params}`)
}

async function saveDemo<T>(update: () => T): Promise<T> {
  const run = () => {
    try {
      if (localStorage.getItem(storageKey) !== null) state = loadState()
    } catch {
      // Continue with in-memory demo state.
    }
    const result = update()
    try {
      localStorage.setItem(storageKey, JSON.stringify(state))
    } catch {
      // This session still retains the updated state.
    }
    return result
  }
  return typeof navigator !== 'undefined' && navigator.locks
    ? navigator.locks.request(storageKey, run)
    : run()
}

export interface LostFoundFilters {
  query?: string
  area?: string
  from_date?: string
  to_date?: string
  status?: string
}

export interface LostFoundClaim {
  id: number
  question: string
  status: string
  claimant_id?: string
  contact_detail?: string
}

export interface LostFoundItem extends Record<string, string | number | boolean | object | null | undefined> {
  id: number
  kind: 'lost' | 'found'
  title: string
  description: string
  category: string
  area: string
  location: string
  occurred_at: string
  photo_data?: string
  contact_preference: string
  status: 'open' | 'pending_review' | 'handoff' | 'resolved' | 'expired' | string
  is_owner: boolean
  my_claim?: LostFoundClaim | null
  claim_requests?: LostFoundClaim[]
  contact_exchange?: { owner?: string; claimant?: string } | null
}

export async function listLostFoundItems(student_id: string, filters: LostFoundFilters = {}) {
  if (isOffline) return demoListLostFoundItems({ ...filters, student_id }, state) as { items: LostFoundItem[] }
  const params = new URLSearchParams({ student_id })
  Object.entries(filters).forEach(([name, value]) => { if (value) params.set(name, value) })
  return read<{ items: LostFoundItem[] }>(`/api/lost-found/items?${params}`)
}

export async function createLostFoundItem(fields: Fields) {
  if (isOffline) return saveDemo(() => demoCreateLostFoundItem(fields, state))
  return request<{ item: LostFoundItem }>('/api/lost-found/items', fields)
}

export async function createLostFoundClaim(itemId: number, fields: Fields) {
  if (isOffline) return saveDemo(() => demoCreateLostFoundClaim(itemId, fields, state))
  return request<{ item: LostFoundItem; claim: LostFoundClaim }>(`/api/lost-found/items/${itemId}/claims`, fields)
}

export async function decideLostFoundClaim(claimId: number, fields: Fields) {
  if (isOffline) return saveDemo(() => demoDecideLostFoundClaim(claimId, fields, state))
  return request<{ item: LostFoundItem; claim: LostFoundClaim }>(`/api/lost-found/claims/${claimId}/decision`, fields)
}

export async function completeLostFoundHandoff(itemId: number, fields: Fields) {
  if (isOffline) return saveDemo(() => demoCompleteLostFoundHandoff(itemId, fields, state))
  return request<{ item: LostFoundItem }>(`/api/lost-found/items/${itemId}/handoff`, fields)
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
