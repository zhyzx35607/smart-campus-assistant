import {
  demoChat, demoCompleteLostFoundHandoff, demoCreateLostFoundClaim, demoCreateLostFoundItem,
  demoDecideLostFoundClaim, demoListLostFoundItems, demoTool, initialState,
  demoCreateStudySession, demoJoinStudySession, demoLeaveStudySession, demoListStudySessions,
  type ChatReply, type DemoState, type Fields, type ToolReply,
} from './demo'

const launchOptions = new URLSearchParams(typeof window === 'undefined' ? '' : window.location.hash.slice(1))
const baseUrl = (import.meta.env.VITE_API_BASE_URL || launchOptions.get('api_base'))?.replace(/\/$/, '')
const storageKey = 'nebula-campus-demo-v2'
export const isOffline = !baseUrl

export function courseCalendarDownloadHref(path: string): string | null {
  if (!baseUrl || !/^\/api\/course-calendar\/export\?student_id=[A-Za-z0-9_-]{1,32}$/.test(path)) {
    return null
  }
  return baseUrl + path
}

export interface RoomFinderQuery extends Fields {
  student_id: string
  date: string
  start: string
  end: string
  campus?: string
  room_type?: string
  building?: string
  min_capacity?: number
  capacity?: number
}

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

export interface CampusEvent {
  id: number
  title: string
  description: string
  date: string
  start_time: string
  end_time: string
  location: string
  registration_info: string | null
  is_favorite: boolean
}

const campusEventFavoritesKey = (student_id: string) =>
  `nebula-campus-event-favorites-v1:${encodeURIComponent(student_id)}`

function localCampusEventFavorites(student_id: string): string[] {
  try {
    const favorites = localStorage.getItem(campusEventFavoritesKey(student_id))
    if (favorites) return JSON.parse(favorites) as string[]
  } catch {
    // Keep event favorites usable in memory when browser storage is unavailable.
  }
  return []
}

function saveLocalCampusEventFavorites(student_id: string, favorites: string[]): void {
  try {
    localStorage.setItem(campusEventFavoritesKey(student_id), JSON.stringify(favorites))
  } catch {
    // The current browser session still holds the updated favorites.
  }
}

function localCampusEventDate(daysAhead: number): string {
  const date = new Date()
  date.setDate(date.getDate() + daysAhead)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function localCampusEvents(student_id: string): CampusEvent[] {
  const favorites = new Set(localCampusEventFavorites(student_id))
  return [
    {
      id: 1, title: '星图社团体验市集', description: '认识校园社团，体验手作、桌游与公益活动。',
      date: localCampusEventDate(1), start_time: '16:00', end_time: '19:00', location: '星图广场',
      registration_info: '无需报名，现场参与。',
    },
    {
      id: 2, title: '校园夜空观测会', description: '跟随天文社认识当晚星座，并体验望远镜观测。',
      date: localCampusEventDate(3), start_time: '19:00', end_time: '21:00', location: '星轨天文台',
      registration_info: '请通过校园活动中心提前报名。',
    },
    {
      id: 3, title: '旧物创意工作坊', description: '带一件闲置小物，和同学一起改造再利用。',
      date: localCampusEventDate(6), start_time: '14:00', end_time: '16:00', location: '晨光教学楼 204',
      registration_info: null,
    },
  ].map((event) => ({ ...event, is_favorite: favorites.has(String(event.id)) }))
}

export async function listCampusEvents(
  student_id: string, from_date?: string, to_date?: string,
): Promise<{ items: CampusEvent[] }> {
  if (isOffline) {
    const items = localCampusEvents(student_id).filter((event) =>
      (!from_date || event.date >= from_date) && (!to_date || event.date <= to_date),
    )
    return { items }
  }
  const params = new URLSearchParams({ student_id })
  if (from_date) params.set('from_date', from_date)
  if (to_date) params.set('to_date', to_date)
  return read(`/api/campus-events?${params}`)
}

export async function favoriteCampusEvent(event_id: number, student_id: string): Promise<{ item: CampusEvent }> {
  if (!isOffline) return request(`/api/campus-events/${event_id}/favorite`, { student_id })
  const item = localCampusEvents(student_id).find((event) => event.id === event_id)
  if (!item) throw Error('没有找到这个校园活动。')
  const favorites = new Set(localCampusEventFavorites(student_id))
  favorites.add(String(event_id))
  saveLocalCampusEventFavorites(student_id, [...favorites])
  return { item: { ...item, is_favorite: true } }
}

export async function unfavoriteCampusEvent(event_id: number, student_id: string): Promise<{ item: CampusEvent }> {
  if (!isOffline) {
    const params = new URLSearchParams({ student_id })
    return remove(`/api/campus-events/${event_id}/favorite?${params}`)
  }
  const item = localCampusEvents(student_id).find((event) => event.id === event_id)
  if (!item) throw Error('没有找到这个校园活动。')
  const favorites = new Set(localCampusEventFavorites(student_id))
  favorites.delete(String(event_id))
  saveLocalCampusEventFavorites(student_id, [...favorites])
  return { item: { ...item, is_favorite: false } }
}

export interface ExamStudyTask {
  id: number
  instructor_id: string
  instructor_name: string
  course_code: string
  course_title: string
  date: string
  start: string
  end: string
  location: string
  notes?: string
  status: 'available' | 'booked'
  student_id?: string | null
}

export interface ExamStudyPlan {
  id: number
  student_id: string
  appointment_status?: 'booked' | 'cancelled'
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

export interface CourseworkItem {
  id: number | string
  student_id: string
  title: string
  course: string
  due_at: string
  notes: string | null
  submit_url: string | null
  completed: boolean
  completed_at: string | null
  due_group: 'today' | 'upcoming' | 'overdue' | 'later' | 'completed'
  priority: 'low' | 'medium' | 'high'
  steps: CourseworkStep[]
  progress: number
}

export interface CourseworkStep {
  id: string
  text: string
  completed: boolean
}

export interface CourseworkInput {
  student_id: string
  title: string
  course: string
  due_at: string
  notes?: string
  submit_url?: string
  priority?: CourseworkItem['priority']
  steps?: CourseworkStep[]
}

export interface AssignmentFocusItem extends CourseworkItem {
  focus_added_at: string
}

export interface AssignmentFocus {
  recent_items: CourseworkItem[]
  today_items: AssignmentFocusItem[]
}

export interface ExamItineraryItem {
  id: number | string
  student_id: string
  course: string | null
  title: string
  date: string
  start: string
  duration_minutes: number
  location: string
  notes: string | null
  packing_items: string | null
}

export interface ExamItineraryInput {
  student_id: string
  course?: string
  title: string
  date: string
  start: string
  duration_minutes: number
  location: string
  notes?: string
  packing_items?: string
}

export interface CourseCalendarCourse {
  id: number | string
  title: string
  weekday: number
  start: string
  end: string
  building?: string | null
  classroom?: string | null
  teaching_weeks?: string | null
  week_parity?: 'odd' | 'even' | null
}

export interface CourseCalendarAdjustment {
  schedule_id?: number | string | null
  date: string
  original_date?: string | null
  action: string
  title?: string | null
  course?: string | null
  start?: string | null
  end?: string | null
  building?: string | null
  classroom?: string | null
  reason?: string | null
}

export interface CourseCalendar {
  semester: { name: string; start: string; end: string; time_zone: string }
  courses: CourseCalendarCourse[]
  adjustments: CourseCalendarAdjustment[]
}

export interface CourseCalendarConflictCourse {
  title: string
  start: string
  end: string
  location: string
}

export interface CourseCalendarConflict {
  date: string
  weekday: number
  overlap_start: string
  overlap_end: string
  courses: CourseCalendarConflictCourse[]
}

export interface CourseCalendarConflicts {
  semester: CourseCalendar['semester']
  conflict_count: number
  conflicts: CourseCalendarConflict[]
}

export interface CourseCalendarWeeklyConflicts extends CourseCalendarConflicts {
  week: number
  week_start: string
  week_end: string
  course_count: number
}

export interface CourseNote {
  id: number | string
  student_id: string
  course: string
  title: string
  date: string
  content: string
  created_at: string
  updated_at: string
}

export interface CourseNoteInput {
  student_id: string
  course: string
  title: string
  date: string
  content: string
}

export interface StudyGapPlan {
  id: number
  student_id: string
  task: string
  date: string
  start: string
  end: string
  created_at: string
  updated_at: string
  conflicts?: StudyGapConflict[]
}

export interface StudyGapPlanInput {
  student_id: string
  task?: string
  date?: string
  start?: string
  end?: string
}

export interface StudyGapConflict {
  kind: string
  title: string
  start: string
  end: string
}

export interface StudyGapDay {
  date: string
  classes: { course: string; start: string; end: string; room: string }[]
  plans: (Pick<StudyGapPlan, 'id' | 'task' | 'date' | 'start' | 'end'> & { conflicts: StudyGapConflict[] })[]
  free_slots: { date: string; start: string; end: string; duration_minutes: number }[]
}

export async function listStudyGapPlans(
  studentId: string, startDate?: string, endDate?: string,
): Promise<{ items: StudyGapPlan[]; days: StudyGapDay[] }> {
  if (isOffline) throw Error('连接校园服务后才能读取课表空档和自习计划。')
  const params = new URLSearchParams({ student_id: studentId })
  if (startDate) params.set('start_date', startDate)
  if (endDate) params.set('end_date', endDate)
  return read(`/api/study-gap-plans?${params}`)
}

export async function createStudyGapPlan(
  fields: Required<StudyGapPlanInput>,
): Promise<{ item: StudyGapPlan; conflicts: StudyGapConflict[] }> {
  if (isOffline) throw Error('连接校园服务后才能保存自习计划。')
  return request('/api/study-gap-plans', fields)
}

export async function updateStudyGapPlan(
  id: number, fields: StudyGapPlanInput,
): Promise<{ item: StudyGapPlan; conflicts: StudyGapConflict[] }> {
  if (isOffline) throw Error('连接校园服务后才能修改自习计划。')
  return request(`/api/study-gap-plans/${id}`, fields, 'PATCH')
}

export async function deleteStudyGapPlan(id: number, studentId: string): Promise<{ deleted: boolean }> {
  if (isOffline) throw Error('连接校园服务后才能删除自习计划。')
  const params = new URLSearchParams({ student_id: studentId })
  return remove(`/api/study-gap-plans/${id}?${params}`)
}

export async function getCourseCalendar(student_id: string): Promise<CourseCalendar> {
  if (isOffline) throw Error('连接校园服务后才能读取个人课表。')
  const params = new URLSearchParams({ student_id })
  return read(`/api/course-calendar?${params}`)
}

export function getCourseCalendarConflicts(student_id: string): Promise<CourseCalendarConflicts>
export function getCourseCalendarConflicts(student_id: string, week: number): Promise<CourseCalendarWeeklyConflicts>
export async function getCourseCalendarConflicts(
  student_id: string, week?: number,
): Promise<CourseCalendarConflicts | CourseCalendarWeeklyConflicts> {
  if (isOffline) throw Error('连接校园服务后才能检查个人课表冲突。')
  const params = new URLSearchParams({ student_id })
  if (week !== undefined) params.set('week', String(week))
  return read(`/api/course-calendar/conflicts?${params}`)
}

function normalizeCourseNote(item: CourseNote | (Omit<CourseNote, 'date'> & { date?: string; note_date?: string })): CourseNote {
  const { note_date, ...note } = item as CourseNote & { note_date?: string }
  return { ...note, date: item.date || note_date || '' }
}

export async function listCourseNotes(
  student_id: string, course = '', keyword = '',
): Promise<{ items: CourseNote[] }> {
  if (isOffline) throw Error('连接校园服务后才能读取课程笔记。')
  const params = new URLSearchParams({ student_id })
  if (course) params.set('course', course)
  if (keyword) params.set('keyword', keyword)
  const response = await read<{ items: (CourseNote | (Omit<CourseNote, 'date'> & { date?: string; note_date?: string }))[] }>(`/api/course-notes?${params}`)
  return { items: response.items.map(normalizeCourseNote) }
}

export async function createCourseNote(fields: CourseNoteInput): Promise<{ item: CourseNote }> {
  if (isOffline) throw Error('连接校园服务后才能保存课程笔记。')
  const response = await request<{ item: CourseNote | (Omit<CourseNote, 'date'> & { date?: string; note_date?: string }) }>('/api/course-notes', fields)
  return { item: normalizeCourseNote(response.item) }
}

export async function getCourseNote(id: number | string, student_id: string): Promise<{ item: CourseNote }> {
  if (isOffline) throw Error('连接校园服务后才能读取课程笔记。')
  const params = new URLSearchParams({ student_id })
  const response = await read<{ item: CourseNote | (Omit<CourseNote, 'date'> & { date?: string; note_date?: string }) }>(`/api/course-notes/${encodeURIComponent(id)}?${params}`)
  return { item: normalizeCourseNote(response.item) }
}

export async function updateCourseNote(id: number | string, fields: CourseNoteInput): Promise<{ item: CourseNote }> {
  if (isOffline) throw Error('连接校园服务后才能修改课程笔记。')
  const response = await request<{ item: CourseNote | (Omit<CourseNote, 'date'> & { date?: string; note_date?: string }) }>(`/api/course-notes/${encodeURIComponent(id)}`, fields, 'PATCH')
  return { item: normalizeCourseNote(response.item) }
}

export async function deleteCourseNote(id: number | string, student_id: string): Promise<{ deleted: boolean }> {
  if (isOffline) throw Error('连接校园服务后才能删除课程笔记。')
  const params = new URLSearchParams({ student_id })
  return remove(`/api/course-notes/${encodeURIComponent(id)}?${params}`)
}

export async function exportCourseCalendar(
  student_id: string,
  reminder_minutes: number,
): Promise<string> {
  if (isOffline) throw Error('连接校园服务后才能导出个人课表。')
  const response = await fetch(baseUrl + '/api/course-calendar/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ student_id, reminder_minutes }),
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `日历导出失败（${response.status}）。`)
  }
  return response.text()
}

export async function getCourseCalendarWeek(student_id: string, week: number): Promise<string> {
  if (isOffline) throw Error('连接校园服务后才能读取服务端个人课表。')
  const params = new URLSearchParams({ student_id, week: String(week) })
  const response = await fetch(`${baseUrl}/api/course-calendar/export?${params}`)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `日历读取失败（${response.status}）。`)
  }
  return response.text()
}

const examItineraryStorageKey = (student_id: string) => `nebula-exam-itinerary-v1:${encodeURIComponent(student_id)}`

function localExamItinerary(student_id: string): ExamItineraryItem[] {
  try {
    const saved = localStorage.getItem(examItineraryStorageKey(student_id))
    if (saved) return JSON.parse(saved) as ExamItineraryItem[]
  } catch {
    // Keep the local demo usable when browser storage is unavailable.
  }
  return []
}

function saveLocalExamItinerary(student_id: string, items: ExamItineraryItem[]): void {
  try {
    localStorage.setItem(examItineraryStorageKey(student_id), JSON.stringify(items))
  } catch {
    // The current browser session still holds the updated list.
  }
}

export async function listExamItinerary(student_id: string): Promise<{ items: ExamItineraryItem[]; upcoming?: ExamItineraryItem[] }> {
  if (isOffline) return { items: localExamItinerary(student_id) }
  const params = new URLSearchParams({ student_id })
  return read(`/api/exam-itinerary?${params}`)
}

export async function createExamItinerary(fields: ExamItineraryInput): Promise<{ item: ExamItineraryItem }> {
  if (isOffline) {
    const item: ExamItineraryItem = {
      ...fields,
      id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      course: fields.course || null,
      notes: fields.notes || null,
      packing_items: fields.packing_items || null,
    }
    saveLocalExamItinerary(fields.student_id, [...localExamItinerary(fields.student_id), item])
    return { item }
  }
  return request('/api/exam-itinerary', fields)
}

export async function updateExamItinerary(
  id: number | string, fields: ExamItineraryInput,
): Promise<{ item: ExamItineraryItem }> {
  if (isOffline) {
    const items = localExamItinerary(fields.student_id)
    const updated = items.find((item) => String(item.id) === String(id))
    if (!updated) throw Error('未找到这场考试。')
    Object.assign(updated, fields, {
      course: fields.course || null,
      notes: fields.notes || null,
      packing_items: fields.packing_items || null,
    })
    saveLocalExamItinerary(fields.student_id, items)
    return { item: updated }
  }
  return request(`/api/exam-itinerary/${id}`, fields, 'PATCH')
}

export async function deleteExamItinerary(id: number | string, student_id: string): Promise<{ deleted: boolean }> {
  if (isOffline) {
    saveLocalExamItinerary(student_id, localExamItinerary(student_id).filter((item) => String(item.id) !== String(id)))
    return { deleted: true }
  }
  const params = new URLSearchParams({ student_id })
  return remove(`/api/exam-itinerary/${id}?${params}`)
}

const courseworkStorageKey = (student_id: string) => `nebula-coursework-deadlines-v1:${encodeURIComponent(student_id)}`

function localCoursework(student_id: string): CourseworkItem[] {
  try {
    const saved = localStorage.getItem(courseworkStorageKey(student_id))
    if (saved) return JSON.parse(saved) as CourseworkItem[]
  } catch {
    // Keep the local demo usable when browser storage is unavailable.
  }
  return []
}

function saveLocalCoursework(student_id: string, items: CourseworkItem[]): void {
  try {
    localStorage.setItem(courseworkStorageKey(student_id), JSON.stringify(items))
  } catch {
    // The current browser session still holds the updated list.
  }
}

const assignmentFocusStorageKey = (student_id: string) => `nebula-assignment-focus-v1:${encodeURIComponent(student_id)}`

function localAssignmentFocus(student_id: string): AssignmentFocusItem[] {
  try {
    const saved = localStorage.getItem(assignmentFocusStorageKey(student_id))
    if (saved) return JSON.parse(saved) as AssignmentFocusItem[]
  } catch {
    // Keep the local demo usable when browser storage is unavailable.
  }
  return []
}

function saveLocalAssignmentFocus(student_id: string, items: AssignmentFocusItem[]): void {
  try {
    localStorage.setItem(assignmentFocusStorageKey(student_id), JSON.stringify(items))
  } catch {
    // The current browser session still holds the updated list.
  }
}

export async function listAssignmentFocus(
  student_id: string, time_zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai',
): Promise<AssignmentFocus> {
  if (!isOffline) {
    const params = new URLSearchParams({ student_id, time_zone })
    return read(`/api/assignment-focus?${params}`)
  }
  const coursework = refreshLocalCoursework(student_id, localCoursework(student_id))
  const courseworkById = new Map(coursework.map((item) => [String(item.id), item]))
  const focus = localAssignmentFocus(student_id)
    .flatMap((entry) => {
      const item = courseworkById.get(String(entry.id))
      return item ? [{ ...item, focus_added_at: entry.focus_added_at }] : []
    })
    .sort((a, b) => a.due_at.localeCompare(b.due_at))
  saveLocalAssignmentFocus(student_id, focus)
  const selectedIds = new Set(focus.map((item) => String(item.id)))
  const lastRecentDeadline = Date.now() + 14 * 24 * 60 * 60 * 1000
  const recent_items = coursework.filter((item) => !item.completed
    && new Date(item.due_at).getTime() <= lastRecentDeadline
    && !selectedIds.has(String(item.id)))
    .sort((a, b) => a.due_at.localeCompare(b.due_at))
  return { recent_items, today_items: focus }
}

export async function addAssignmentFocus(id: number | string, student_id: string): Promise<{ item: AssignmentFocusItem }> {
  if (!isOffline) return request(`/api/assignment-focus/${id}`, { student_id })
  const coursework = localCoursework(student_id).find((item) => String(item.id) === String(id))
  if (!coursework) throw Error('未找到这项课程作业。')
  const focus = localAssignmentFocus(student_id)
  const existing = focus.find((item) => String(item.id) === String(id))
  const item = { ...coursework, focus_added_at: existing?.focus_added_at ?? new Date().toISOString() }
  if (!existing) saveLocalAssignmentFocus(student_id, [...focus, item])
  return { item }
}

export async function removeAssignmentFocus(id: number | string, student_id: string): Promise<{ deleted: boolean }> {
  if (!isOffline) {
    const params = new URLSearchParams({ student_id })
    return remove(`/api/assignment-focus/${id}?${params}`)
  }
  saveLocalAssignmentFocus(student_id, localAssignmentFocus(student_id).filter((item) => String(item.id) !== String(id)))
  return { deleted: true }
}

export async function setAssignmentFocusCompletion(
  id: number | string, student_id: string, completed: boolean,
): Promise<{ item: AssignmentFocusItem }> {
  if (!isOffline) return request(`/api/assignment-focus/${id}/completion`, { student_id, completed }, 'PATCH')
  const selected = localAssignmentFocus(student_id).find((item) => String(item.id) === String(id))
  if (!selected) throw Error('这项作业尚未加入今日清单。')
  await setCourseworkCompletion(id, student_id, completed)
  const updated = localCoursework(student_id).find((item) => String(item.id) === String(id))
  if (!updated) throw Error('未找到这项课程作业。')
  return { item: { ...updated, focus_added_at: selected.focus_added_at } }
}

function localDueGroup(item: CourseworkItem): CourseworkItem['due_group'] {
  if (item.completed) return 'completed'
  const now = new Date()
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const tomorrow = new Date(today)
  tomorrow.setDate(tomorrow.getDate() + 1)
  const weekAfter = new Date(today)
  weekAfter.setDate(weekAfter.getDate() + 8)
  const deadline = new Date(item.due_at)
  if (deadline <= now) return 'overdue'
  if (deadline < tomorrow) return 'today'
  if (deadline < weekAfter) return 'upcoming'
  return 'later'
}

function refreshLocalCoursework(student_id: string, items: CourseworkItem[]): CourseworkItem[] {
  const refreshed = items.map((item) => {
    const steps = (item.steps ?? []).map((step) => ({ ...step, id: step.id || `local-step-${Math.random().toString(36).slice(2, 9)}` }))
    const progress = steps.length ? Math.round(steps.filter((step) => step.completed).length * 100 / steps.length) : 0
    return { ...item, priority: item.priority ?? 'medium', steps, progress, due_group: localDueGroup(item) }
  })
  saveLocalCoursework(student_id, refreshed)
  return refreshed
}

function courseworkDateKey(value: string, time_zone: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 10)
  try {
    const parts = new Intl.DateTimeFormat('en', {
      timeZone: time_zone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(date)
    const values = Object.fromEntries(parts.map(({ type, value: part }) => [type, part]))
    return `${values.year}-${values.month}-${values.day}`
  } catch {
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
    return local.toISOString().slice(0, 10)
  }
}

export async function listCoursework(
  student_id: string,
  course = '',
  time_zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai',
  due_from = '',
  due_to = '',
): Promise<{ items: CourseworkItem[] }> {
  if (isOffline) {
    const items = refreshLocalCoursework(student_id, localCoursework(student_id))
      .filter((item) => !course || item.course === course)
      .filter((item) => !due_from || courseworkDateKey(item.due_at, time_zone) >= due_from)
      .filter((item) => !due_to || courseworkDateKey(item.due_at, time_zone) <= due_to)
      .sort((a, b) => a.due_at.localeCompare(b.due_at))
    return { items }
  }
  const params = new URLSearchParams({ student_id, time_zone })
  if (course) params.set('course', course)
  if (due_from) params.set('due_from', due_from)
  if (due_to) params.set('due_to', due_to)
  return read(`/api/coursework?${params}`)
}

export async function exportCourseworkCalendar(student_id: string, course = ''): Promise<Blob> {
  if (isOffline) throw Error('连接校园服务后才能导出课程作业日历。')
  const params = new URLSearchParams({ student_id, include_completed: 'false', reminder_minutes: '60' })
  if (course) params.set('course', course)
  const response = await fetch(`${baseUrl}/api/coursework/export?${params}`)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `日历导出失败（${response.status}）。`)
  }
  return response.blob()
}

export async function createCoursework(fields: CourseworkInput): Promise<{ item: CourseworkItem }> {
  if (isOffline) {
    const item: CourseworkItem = {
      ...fields,
      id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      notes: fields.notes ?? null,
      submit_url: fields.submit_url ?? null,
      priority: fields.priority ?? 'medium',
      steps: fields.steps ?? [],
      completed: false,
      completed_at: null,
      due_group: 'today',
      progress: 0,
    }
    const items = refreshLocalCoursework(fields.student_id, [...localCoursework(fields.student_id), item])
    return { item: items.find((entry) => entry.id === item.id)! }
  }
  return request('/api/coursework', fields)
}

export async function updateCoursework(id: number | string, fields: CourseworkInput): Promise<{ item: CourseworkItem }> {
  if (isOffline) {
    const items = localCoursework(fields.student_id).map((item) => String(item.id) === String(id) ? { ...item, ...fields } : item)
    const updated = refreshLocalCoursework(fields.student_id, items).find((item) => String(item.id) === String(id))
    if (!updated) throw Error('未找到这项课程作业。')
    return { item: updated }
  }
  return request(`/api/coursework/${id}`, fields, 'PATCH')
}

export async function setCourseworkCompletion(
  id: number | string, student_id: string, completed: boolean,
): Promise<{ item: CourseworkItem }> {
  if (isOffline) {
    const items = localCoursework(student_id).map((item) => String(item.id) === String(id)
      ? { ...item, completed, completed_at: completed ? new Date().toISOString() : null }
      : item)
    const updated = refreshLocalCoursework(student_id, items).find((item) => String(item.id) === String(id))
    if (!updated) throw Error('未找到这项课程作业。')
    return { item: updated }
  }
  return request(`/api/coursework/${id}/completion`, { student_id, completed }, 'PATCH')
}

export async function deleteCoursework(id: number | string, student_id: string): Promise<{ deleted: boolean }> {
  if (isOffline) {
    saveLocalCoursework(student_id, localCoursework(student_id).filter((item) => String(item.id) !== String(id)))
    return { deleted: true }
  }
  const params = new URLSearchParams({ student_id })
  return remove(`/api/coursework/${id}?${params}`)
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

export async function downloadExamStudyPlan(planId: number, student_id: string): Promise<void> {
  if (isOffline) throw Error('连接校园服务后才能导出考试复习计划。')
  const params = new URLSearchParams({ student_id })
  const response = await fetch(`${baseUrl}/api/exam-study-plans/${planId}/export?${params}`)
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `日历导出失败（${response.status}）。`)
  }

  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = `exam-study-plan-${planId}.ics`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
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

export async function findAvailableRooms(fields: RoomFinderQuery): Promise<ToolReply> {
  if (isOffline) return demoTool('find_empty_classrooms', fields, state)
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(fields)) {
    if (value !== undefined && value !== '') params.set(name, String(value))
  }
  return read(`/api/room-finder?${params}`)
}
