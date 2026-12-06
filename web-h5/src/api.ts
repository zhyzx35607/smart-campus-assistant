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

export interface OfficeHourSlot {
  id: number
  instructor_id: string
  instructor_name: string
  course_code: string
  course_title: string
  date: string
  start: string
  end: string
  location: string
  notes?: string | null
  status?: 'available' | 'booked' | string
  student_id?: string | null
}

export interface OfficeHourAppointment extends OfficeHourSlot {
  appointment_id: number
  student_id: string
  appointment_status: 'booked' | 'cancelled' | string
}

interface OfflineOfficeHours {
  slots: OfficeHourSlot[]
  appointments: OfficeHourAppointment[]
  nextSlotId: number
  nextAppointmentId: number
}

const officeHoursStorageKey = 'nebula-office-hours-v1'

function loadOfflineOfficeHours(): OfflineOfficeHours {
  try {
    const saved = localStorage.getItem(officeHoursStorageKey)
    if (saved) {
      const value = JSON.parse(saved) as Partial<OfflineOfficeHours>
      if (Array.isArray(value.slots) && Array.isArray(value.appointments)) {
        return {
          slots: value.slots,
          appointments: value.appointments,
          nextSlotId: value.nextSlotId ?? 1,
          nextAppointmentId: value.nextAppointmentId ?? 1,
        }
      }
    }
  } catch {
    // Keep an empty local schedule when browser storage is unavailable.
  }
  return { slots: [], appointments: [], nextSlotId: 1, nextAppointmentId: 1 }
}

let offlineOfficeHours = loadOfflineOfficeHours()

function officeHourIsUpcoming(slot: OfficeHourSlot) {
  const now = new Date()
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
  return `${slot.date} ${slot.start}` > now.toISOString().slice(0, 16).replace('T', ' ')
}

function saveOfflineOfficeHours<T>(update: () => T): T {
  offlineOfficeHours = loadOfflineOfficeHours()
  const result = update()
  try {
    localStorage.setItem(officeHoursStorageKey, JSON.stringify(offlineOfficeHours))
  } catch {
    // Keep the current session usable when local storage is unavailable.
  }
  return result
}

export async function listOfficeHourSlots(filters: { course_code?: string; instructor_id?: string } = {}) {
  if (!isOffline) {
    const params = new URLSearchParams()
    if (filters.course_code?.trim()) params.set('course_code', filters.course_code.trim())
    if (filters.instructor_id?.trim()) params.set('instructor_id', filters.instructor_id.trim())
    const query = params.size ? `?${params}` : ''
    return read<{ items: OfficeHourSlot[] }>(`/api/office-hours/slots${query}`)
  }
  const course = filters.course_code?.trim().toLocaleLowerCase()
  const instructor = filters.instructor_id?.trim().toLocaleLowerCase()
  return {
    items: offlineOfficeHours.slots.filter((slot) => officeHourIsUpcoming(slot)
      && (!course || `${slot.course_code} ${slot.course_title}`.toLocaleLowerCase().includes(course))
      && (!instructor || slot.instructor_id.toLocaleLowerCase() === instructor)
      && !offlineOfficeHours.appointments.some((appointment) => appointment.id === slot.id && appointment.appointment_status === 'booked')),
  }
}

export async function createOfficeHourSlot(fields: Fields) {
  if (!isOffline) return request<{ item: OfficeHourSlot }>('/api/office-hours/slots', fields)
  return saveOfflineOfficeHours(() => {
    const item = { ...fields, id: offlineOfficeHours.nextSlotId++ } as unknown as OfficeHourSlot
    offlineOfficeHours.slots.push(item)
    return { item }
  })
}

export async function listOfficeHourAppointments(filters: { student_id?: string; instructor_id?: string }) {
  if (!isOffline) {
    const params = new URLSearchParams()
    if (filters.student_id) params.set('student_id', filters.student_id)
    if (filters.instructor_id) params.set('instructor_id', filters.instructor_id)
    return read<{ items: OfficeHourAppointment[] }>(`/api/office-hours/appointments?${params}`)
  }
  return {
    items: offlineOfficeHours.appointments.filter((appointment) => appointment.appointment_status === 'booked'
      && officeHourIsUpcoming(appointment)
      && (!filters.student_id || appointment.student_id === filters.student_id)
      && (!filters.instructor_id || appointment.instructor_id === filters.instructor_id)),
  }
}

export async function bookOfficeHourSlot(slotId: number, student_id: string) {
  if (!isOffline) return request<{ item: OfficeHourAppointment }>(`/api/office-hours/slots/${slotId}/book`, { student_id })
  return saveOfflineOfficeHours(() => {
    const slot = offlineOfficeHours.slots.find((item) => item.id === slotId)
    if (!slot || offlineOfficeHours.appointments.some((item) => item.id === slotId && item.appointment_status === 'booked')) {
      throw Error('该时段已不可预约，请刷新列表。')
    }
    const appointment: OfficeHourAppointment = {
      ...slot, id: slot.id, appointment_id: offlineOfficeHours.nextAppointmentId++, student_id, appointment_status: 'booked', status: 'booked',
    }
    offlineOfficeHours.appointments.push(appointment)
    return { item: appointment }
  })
}

export async function cancelOfficeHourAppointment(appointmentId: number, student_id: string) {
  if (!isOffline) return request<{ item: OfficeHourAppointment }>(`/api/office-hours/appointments/${appointmentId}/cancel`, { student_id })
  return saveOfflineOfficeHours(() => {
    const appointment = offlineOfficeHours.appointments.find((item) => item.appointment_id === appointmentId && item.student_id === student_id && item.appointment_status === 'booked')
    if (!appointment) throw Error('找不到可以取消的教师预约。')
    appointment.appointment_status = 'cancelled'
    return { item: appointment }
  })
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

async function read<T>(path: string): Promise<T> {
  const response = await fetch(baseUrl + path)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json()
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
