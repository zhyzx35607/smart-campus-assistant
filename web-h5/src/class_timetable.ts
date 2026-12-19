import {
  expandSemester, exportSemesterCalendar, mapTimetableRows, parseCsv, parseWeeks, validateSemesterOptions,
} from './semester_calendar'
import type { CalendarMeeting, CalendarOccurrence, ColumnMapping, SemesterOptions } from './semester_calendar'
import { findFreeStudySlots } from './study_time_slots'
import { exportCourseCalendar, getCourseCalendar, getCourseCalendarConflicts, getCourseCalendarWeek, isOffline, listCoursework, listExamItinerary } from './api'
import type { CourseworkItem, CourseCalendar, CourseCalendarAdjustment, CourseCalendarConflicts, CourseCalendarCourse, CourseCalendarWeeklyConflicts, ExamItineraryItem } from './api'
import { courseworkProgressMarkup, formatCourseworkDeadline, safeSubmitUrl } from './coursework_deadlines'
import './class_timetable.css'

type View = 'week' | 'agenda'
interface Exclusion { date: string; reason: string }
interface SavedTimetable {
  meetings: CalendarMeeting[]
  options: SemesterOptions
  exclusions: Exclusion[]
  view: View
  week: number
}
interface TeachingWeekRange { start: string; end: string }
interface WeeklyCalendarEvent { start: string; end: string; title: string; location: string; timeZone: string }
interface WeeklyCalendarPreview {
  key: string
  studentId: string
  week: number
  range: TeachingWeekRange
  ics: string
  events: WeeklyCalendarEvent[]
}
interface PersonalCalendarPreview {
  studentId: string
  reminderMinutes: number
  ics: string
  eventCount: number
  range: string
  timeZone: string
}

const storageKey = 'nebula-class-timetable-v1'
const days = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
const dayOptions = days.map((day, index) => `<option value="${index + 1}">${day}</option>`).join('')
const labels: Record<keyof ColumnMapping, string> = {
  course: '课程', weekday: '星期', start: '开始时间', end: '结束时间', room: '教室', weeks: '教学周',
}
const aliases: Record<keyof ColumnMapping, string[]> = {
  course: ['course', 'coursename', 'classname', 'subject', '课程', '课程名称'],
  weekday: ['weekday', 'day', '星期', '周几'],
  start: ['start', 'starttime', 'from', '开始时间', '开始'],
  end: ['end', 'endtime', 'to', '结束时间', '结束'],
  room: ['room', 'classroom', 'location', '教室', '地点'],
  weeks: ['weeks', 'teachingweeks', 'week', 'weektype', 'weekparity', 'parity', '单双周', '教学周', '周次'],
}
const clean = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))
const validTime = (value: string) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value)

function localDate(date = new Date()): string {
  const adjusted = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return adjusted.toISOString().slice(0, 10)
}

function addDays(date: string, amount: number): string {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + amount)).toISOString().slice(0, 10)
}

function weekStart(date: string): string {
  const [year, month, day] = date.split('-').map(Number)
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay() || 7
  return addDays(date, 1 - weekday)
}

function teachingWeekCount(start: string, end: string): number {
  const firstMonday = weekStart(start)
  return Math.floor((Date.parse(`${end}T00:00:00Z`) - Date.parse(`${firstMonday}T00:00:00Z`)) / (7 * 24 * 60 * 60 * 1000)) + 1
}

function teachingWeekRange(start: string, end: string, week: number): TeachingWeekRange | null {
  const count = teachingWeekCount(start, end)
  if (!Number.isInteger(week) || week < 1 || week > count) return null
  const firstMonday = weekStart(start)
  const weekStartDate = addDays(firstMonday, (week - 1) * 7)
  return { start: weekStartDate, end: addDays(weekStartDate, 6) }
}

function decodeIcsText(value: string): string {
  return value.replace(/\\([nN,;\\])/g, (_match, escaped: string) => {
    if (escaped.toLowerCase() === 'n') return '\n'
    return escaped
  }).replace(/\\(.)/g, '$1')
}

function parseIcsDateTime(value: string): { date: string; time: string; stamp: number } {
  const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})$/.exec(value)
  if (!match) throw new Error('服务端返回的课程日历时间格式无效。')
  const [, yearText, monthText, dayText, hourText, minuteText, secondText] = match
  const [year, month, day, hour, minute, second] = [yearText, monthText, dayText, hourText, minuteText, secondText].map(Number)
  const stamp = Date.UTC(year, month - 1, day, hour, minute, second)
  const parsed = new Date(stamp)
  if (parsed.getUTCFullYear() !== year || parsed.getUTCMonth() + 1 !== month || parsed.getUTCDate() !== day
    || hour > 23 || minute > 59 || second > 59) {
    throw new Error('服务端返回的课程日历时间格式无效。')
  }
  return { date: `${yearText}-${monthText}-${dayText}`, time: `${hourText}:${minuteText}`, stamp }
}

function parseWeeklyCalendar(ics: string, range: TeachingWeekRange): WeeklyCalendarEvent[] {
  const lines = ics.replace(/\r\n?/g, '\n').split('\n')
  const unfolded: string[] = []
  for (const line of lines) {
    if (/^[ \t]/.test(line)) {
      if (!unfolded.length) throw new Error('服务端返回的课程日历格式无效。')
      unfolded[unfolded.length - 1] += line.slice(1)
    } else if (line) {
      unfolded.push(line)
    }
  }
  if (unfolded[0] !== 'BEGIN:VCALENDAR' || unfolded[unfolded.length - 1] !== 'END:VCALENDAR') {
    throw new Error('服务端返回的课程日历格式无效。')
  }
  const events: WeeklyCalendarEvent[] = []
  let properties: Map<string, { params: string[]; value: string }[]> | null = null
  for (const line of unfolded) {
    if (line === 'BEGIN:VEVENT') {
      if (properties) throw new Error('服务端返回的课程日历格式无效。')
      properties = new Map()
      continue
    }
    if (line === 'END:VEVENT') {
      if (!properties) throw new Error('服务端返回的课程日历格式无效。')
      const one = (name: string) => {
        const found = properties!.get(name) ?? []
        if (found.length !== 1) throw new Error('服务端返回的课程日历缺少必要课程信息。')
        return found[0]
      }
      const startProperty = one('DTSTART')
      const endProperty = one('DTEND')
      const title = decodeIcsText(one('SUMMARY').value)
      const location = decodeIcsText((properties.get('LOCATION') ?? [])[0]?.value ?? '')
      const startZone = startProperty.params.find((parameter) => parameter.startsWith('TZID='))
      const endZone = endProperty.params.find((parameter) => parameter.startsWith('TZID='))
      if (!startZone || startZone !== endZone || !title.trim()) {
        throw new Error('服务端返回的课程日历缺少必要课程信息。')
      }
      const start = parseIcsDateTime(startProperty.value)
      const end = parseIcsDateTime(endProperty.value)
      if (start.stamp >= end.stamp || start.date < range.start || start.date > range.end) {
        throw new Error('服务端返回的课程日期与所选周次不匹配。')
      }
      events.push({
        start: `${start.date} ${start.time}`,
        end: `${end.date} ${end.time}`,
        title,
        location,
        timeZone: startZone.slice('TZID='.length),
      })
      properties = null
      continue
    }
    if (!properties) continue
    const separator = line.indexOf(':')
    if (separator < 1) throw new Error('服务端返回的课程日历格式无效。')
    const [name, ...params] = line.slice(0, separator).split(';')
    const key = name.toUpperCase()
    properties.set(key, [...(properties.get(key) ?? []), { params, value: line.slice(separator + 1) }])
  }
  if (properties) throw new Error('服务端返回的课程日历格式无效。')
  return events
}

function defaults(): SavedTimetable {
  const start = weekStart(localDate())
  return {
    meetings: [],
    options: {
      termStart: start,
      termEnd: addDays(start, 111),
      teachingWeeks: 16,
      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai',
    },
    exclusions: [], view: 'week', week: 1,
  }
}

function load(): SavedTimetable {
  try {
    const saved = localStorage.getItem(storageKey)
    if (saved) {
      const value = JSON.parse(saved) as SavedTimetable
      if (Array.isArray(value.meetings) && value.options && Array.isArray(value.exclusions)) {
        return { ...defaults(), ...value, view: value.view === 'agenda' ? 'agenda' : 'week' }
      }
    }
  } catch {
    // A fresh timetable is ready when storage is empty or unreadable.
  }
  return defaults()
}

export function getLocalTimetableCourses(): string[] {
  return [...new Set(load().meetings.map((meeting) => meeting.course.trim()).filter(Boolean))]
    .sort((first, second) => first.localeCompare(second, 'zh-CN'))
}

function readOptions(form: HTMLFormElement): SemesterOptions {
  const values = new FormData(form)
  return {
    termStart: String(values.get('termStart') ?? ''),
    termEnd: String(values.get('termEnd') ?? ''),
    teachingWeeks: Number(values.get('teachingWeeks')),
    timeZone: String(values.get('timeZone') ?? ''),
  }
}

function makeId(): string {
  return `class-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function localTimeAsUtc(date: string, time: string, timeZone: string): Date {
  const [year, month, day] = date.split('-').map(Number)
  const [hour, minute] = time.split(':').map(Number)
  const localTimestamp = Date.UTC(year, month - 1, day, hour, minute)
  const formatter = new Intl.DateTimeFormat('en', {
    timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  })
  let timestamp = localTimestamp
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const parts = Object.fromEntries(formatter.formatToParts(new Date(timestamp)).map(({ type, value }) => [type, Number(value)]))
    const formattedTimestamp = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
    timestamp += localTimestamp - formattedTimestamp
  }
  return new Date(timestamp)
}

function icsText(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
}

function foldIcsLine(line: string): string[] {
  const result: string[] = []
  let current = ''
  let byteCount = 0
  for (const character of line) {
    const characterBytes = new TextEncoder().encode(character).length
    if (byteCount + characterBytes > 75) {
      result.push(current)
      current = ' '
      byteCount = 1
    }
    current += character
    byteCount += characterBytes
  }
  result.push(current)
  return result
}

function appendExamEvents(calendar: string, exams: ExamItineraryItem[], timeZone: string): string {
  if (exams.length === 0) return calendar

  const timestamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
  const events = exams.flatMap((exam) => {
    const start = localTimeAsUtc(exam.date, exam.start, timeZone)
    const end = new Date(start.getTime() + exam.duration_minutes * 60_000)
    const asUtc = (value: Date) => value.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
    const description = [exam.course, exam.notes, exam.packing_items ? `携带物品：${exam.packing_items}` : '']
      .filter(Boolean).join('\n')
    const lines = [
      'BEGIN:VEVENT',
      `UID:exam-${String(exam.id).replace(/[^a-z\d-]/gi, '')}@smart-campus-assistant`,
      `DTSTAMP:${timestamp}`,
      `DTSTART:${asUtc(start)}`,
      `DTEND:${asUtc(end)}`,
      `SUMMARY:${icsText(exam.title)}`,
      `LOCATION:${icsText(exam.location)}`,
    ]
    if (description) lines.push(`DESCRIPTION:${icsText(description)}`)
    lines.push('END:VEVENT')
    return lines.flatMap(foldIcsLine)
  })
  return calendar.replace(/\r?\nEND:VCALENDAR\r?\n?$/, `\r\n${events.join('\r\n')}\r\nEND:VCALENDAR\r\n`)
}

export function mountClassTimetable(
  root: HTMLElement,
  openCourseFiles: (course: string) => void = () => undefined,
  openCourseNotes: (course: string) => void = () => undefined,
  openGradePlan: (course: string) => void = () => undefined,
): { refresh: (course?: string) => Promise<void> } {
  const state = load()
  let csvRows: string[][] = []
  let editingId = ''
  const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'
  const zones = [...new Set([browserZone, 'Asia/Shanghai', 'America/New_York', 'America/Los_Angeles', 'Europe/London', 'Europe/Paris', 'Australia/Sydney', 'UTC'])]
  const template = 'course,weekday,start,end,room,weeks\nCalculus,1,09:00,10:30,Science 204,1-16\nWriting seminar,3,13:00,14:30,Arts 12,2-16\n'

  root.innerHTML = `
    <div class="ct-app">
      <h2>课表转手机日历</h2>
      <p class="ct-intro">导出当前学期课程，或在此管理个人课表。</p>
      <section class="ct-card" aria-labelledby="ct-personal-calendar-title">
        <div class="ct-heading"><div><h3 id="ct-personal-calendar-title">个人课表日历导出</h3><p>课程、教学周、地点和调课信息来自当前学号的课表。</p></div></div>
        <div id="ct-personal-status" class="ct-notice" role="status" aria-live="polite">正在读取个人课表…</div>
        <section class="ct-personal-conflicts" aria-labelledby="ct-personal-conflicts-title">
          <div class="ct-conflict-heading">
            <h4 id="ct-personal-conflicts-title">课程时间冲突</h4>
            <button id="ct-conflicts-refresh" class="ct-secondary" type="button" ${isOffline ? 'disabled' : ''}>重新检查冲突</button>
          </div>
          <div id="ct-personal-conflicts" role="status" aria-live="polite"></div>
        </section>
        <div id="ct-personal-content" hidden>
          <p id="ct-personal-semester" class="ct-muted"></p>
          <div id="ct-personal-courses"></div>
          <div id="ct-personal-adjustments"></div>
          <div id="ct-personal-exams"></div>
          <div id="ct-personal-coursework"></div>
        </div>
        <div class="ct-personal-actions">
          <label>上课提醒<select id="ct-reminder">
            <option value="0">不提醒</option><option value="10">提前十分钟</option><option value="30">提前三十分钟</option>
          </select></label>
          <button id="ct-export" type="button" ${isOffline ? 'disabled' : ''}>预览日历导出</button>
          <button id="ct-export-download" type="button" disabled>下载日历 (.ics)</button>
        </div>
        <div id="ct-personal-export-status" role="status" aria-live="polite"></div>
        <section class="ct-week-export" aria-labelledby="ct-week-export-title">
          <h4 id="ct-week-export-title">按周预览与导出</h4>
          <div class="ct-week-export-actions">
            <label>服务端教学周<select id="ct-server-week" disabled></select></label>
            <button id="ct-week-preview-button" class="ct-secondary" type="button" disabled>预览所选周</button>
            <button id="ct-week-download" type="button" disabled>下载所选周 (.ics)</button>
            <button id="ct-week-report-copy" class="ct-secondary" type="button" disabled>复制中文报告</button>
          </div>
          <div id="ct-week-conflict-status" role="status" aria-live="polite"></div>
          <div id="ct-week-preview-status" role="status" aria-live="polite"></div>
          <div id="ct-week-report-status" role="status" aria-live="polite"></div>
          <div id="ct-week-preview-events"></div>
        </section>
      </section>
      <section class="ct-card" aria-labelledby="ct-import-title">
        <div class="ct-heading"><div><h3 id="ct-import-title">导入或更新课表</h3><p>课程、星期、开始和结束时间、教室为必填列；CSV 空白教学周必须明确选择，不会默认按每周生成。</p></div>
          <a class="ct-template" download="class-timetable-template.csv">下载 CSV 模板</a></div>
        <label class="ct-file">选择课程 CSV<input id="ct-file" type="file" accept=".csv,text/csv"></label>
        <div id="ct-import-status" role="status" aria-live="polite"></div>
        <div id="ct-mapping-area" hidden>
          <h4>对应 CSV 列</h4>
          <div id="ct-mapping" class="ct-fields"></div>
          <div id="ct-missing-weeks-fields" class="ct-fields">
            <label>CSV 空白教学周处理<select id="ct-missing-weeks">
              <option value="">请选择教学周安排</option>
              <option value="weekly">每周</option>
              <option value="odd">单周</option>
              <option value="even">双周</option>
              <option value="specified">指定周次</option>
            </select></label>
            <label id="ct-missing-weeks-value-wrap" hidden>指定周次<input id="ct-missing-weeks-value" placeholder="例如：1-8,10-16"></label>
          </div>
          <button id="ct-import" type="button">导入并保存课表</button>
        </div>
        <form id="ct-options" class="ct-options">
          <h4>学期设置</h4>
          <div class="ct-fields">
            <label>学期开始<input name="termStart" type="date" required></label>
            <label>学期结束<input name="termEnd" type="date" required></label>
            <label>教学周数<input name="teachingWeeks" type="number" min="1" max="52" required></label>
            <label>时区<select name="timeZone" required>${zones.map((zone) => `<option value="${clean(zone)}">${clean(zone)}</option>`).join('')}</select></label>
          </div>
          <button type="submit" class="ct-secondary">保存学期设置</button>
        </form>
      </section>

      <section class="ct-card" aria-labelledby="ct-exceptions-title">
        <div class="ct-heading"><div><h3 id="ct-exceptions-title">考试与假期例外</h3><p>添加日期并说明原因，该日所有课程都会从预览和导出中排除。</p></div></div>
        <form id="ct-exclusion-form" class="ct-exclusion-form">
          <label>例外日期<input name="date" type="date" required></label>
          <label>原因<input name="reason" maxlength="100" placeholder="例如：国庆节 / 期中考试" required></label>
          <button type="submit">添加例外</button>
        </form>
        <div id="ct-exclusions" aria-live="polite"></div>
      </section>

      <section class="ct-card" aria-labelledby="ct-classes-title">
        <div class="ct-heading"><div><h3 id="ct-classes-title">课程（可手动添加和修改）</h3><p>教学周必填，支持“每周”、单周/双周或 1-8,10-16 这样的指定周次。</p></div></div>
        <form id="ct-class-form" class="ct-class-form">
          <input type="hidden" name="id">
          <label>课程<input name="course" maxlength="100" required></label>
          <label>星期<select name="weekday" required>${dayOptions}</select></label>
          <label>开始<input name="start" type="time" required></label>
          <label>结束<input name="end" type="time" required></label>
          <label>教室<input name="room" maxlength="100"></label>
          <label>教学周<input name="weeks" placeholder="每周 / 单周 / 双周 / 1-16" required></label>
          <div class="ct-class-actions"><button type="submit" id="ct-class-save">添加课程</button><button type="button" id="ct-class-cancel" class="ct-secondary" hidden>取消编辑</button></div>
        </form>
        <div id="ct-overlaps" role="status" aria-live="polite"></div>
        <div id="ct-class-list"></div>
      </section>

      <section class="ct-card" aria-labelledby="ct-calendar-title">
        <div class="ct-heading"><div><h3 id="ct-calendar-title">学期预览</h3><p id="ct-boundaries"></p></div>
          <button id="ct-local-export" type="button">下载本地课表 (.ics)</button></div>
        <div id="ct-local-export-status" role="status" aria-live="polite"></div>
        <div class="ct-toolbar">
          <div class="ct-view-switch" aria-label="课表视图">
            <button type="button" data-ct-view="week" class="ct-secondary">每周</button>
            <button type="button" data-ct-view="agenda" class="ct-secondary">日程</button>
          </div>
          <label id="ct-week-label">教学周<select id="ct-week"></select></label>
        </div>
        <form id="ct-study-form" class="ct-study-form">
          <label>自习日期<select id="ct-study-date" required></select></label>
          <label>查询开始<input id="ct-study-start" type="time" value="08:00" required></label>
          <label>查询结束<input id="ct-study-end" type="time" value="22:00" required></label>
          <label>最短时长（分钟）<input id="ct-study-minutes" type="number" min="1" step="1" value="60" required></label>
          <button id="ct-study-search" type="submit">查找自习时段</button>
        </form>
        <p class="ct-study-disclaimer">结果仅根据本地课表的课程时间计算空档，不代表图书馆、教室等场地实时开放或可用。</p>
        <div id="ct-study-results" class="ct-study-results" role="status" aria-live="polite"><p class="ct-muted">选择日期和查询范围后，查找符合最短时长的课表空档。</p></div>
        <div id="ct-calendar" aria-live="polite"></div>
      </section>
    </div>`

  const find = <T extends HTMLElement = HTMLElement>(id: string) => root.querySelector<T>(`#${id}`)!
  const optionForm = find<HTMLFormElement>('ct-options')
  const classForm = find<HTMLFormElement>('ct-class-form')
  const currentStudent = () => document.querySelector<HTMLInputElement>('#student')?.value.trim() || 'demo-001'
  let personalCalendarRequest = 0
  let personalCalendarExportRequest = 0
  let weeklyCalendarRequest = 0
  let weeklyConflictRequest = 0
  const weeklyPreviewCache = new Map<string, WeeklyCalendarPreview>()
  const weeklyConflictCache = new Map<string, CourseCalendarWeeklyConflicts>()
  let weeklyLoadingKey = ''
  let weeklyError: { key: string; message: string } | null = null
  let weeklyConflictLoadingKey = ''
  let weeklyConflictError: { key: string; message: string } | null = null
  let serverCalendar: CourseCalendar | null = null
  let serverCalendarStudent = ''
  let personalConflicts: CourseCalendarConflicts | null = null
  let personalConflictsStudent = ''
  let personalConflictState: 'waiting' | 'loading' | 'offline' | 'unavailable' | 'loaded' = isOffline ? 'offline' : 'waiting'
  let personalExams: ExamItineraryItem[] = []
  let personalExamsStudent = ''
  let personalCoursework: CourseworkItem[] = []
  let personalCourseworkStudent = ''
  let selectedStudyDate = ''
  let studySearchStarted = false
  let personalCalendarPreview: PersonalCalendarPreview | null = null
  let personalCalendarPreviewLoading = false
  const personalStatus = (message: string, error = false) => {
    find('ct-personal-status').innerHTML = `<p class="ct-notice${error ? ' ct-error' : ''}">${clean(message)}</p>`
  }
  const renderPersonalExportButtons = () => {
    const studentId = currentStudent()
    const hasCalendar = serverCalendarStudent === studentId && Boolean(serverCalendar)
    const hasExams = personalExamsStudent === studentId && personalExams.length > 0
    const reminderMinutes = Number(find<HTMLSelectElement>('ct-reminder').value)
    const previewIsCurrent = personalCalendarPreview?.studentId === studentId
      && personalCalendarPreview.reminderMinutes === reminderMinutes
    find<HTMLButtonElement>('ct-export').disabled = personalCalendarPreviewLoading || (!hasCalendar && !hasExams)
    find<HTMLButtonElement>('ct-export-download').disabled = !previewIsCurrent
  }
  const invalidatePersonalCalendarPreview = (message = '') => {
    personalCalendarExportRequest += 1
    personalCalendarPreview = null
    personalCalendarPreviewLoading = false
    find('ct-personal-export-status').innerHTML = message
      ? `<p class="ct-notice">${clean(message)}</p>`
      : ''
    renderPersonalExportButtons()
  }
  const renderPersonalConflicts = () => {
    const target = find('ct-personal-conflicts')
    if (personalConflictState === 'offline') {
      target.innerHTML = '<p class="ct-muted">离线模式不提供服务端课表冲突检查；本地课表不会用于推断冲突。</p>'
      return
    }
    if (personalConflictState === 'waiting') {
      target.innerHTML = '<p class="ct-muted">读取个人课表时将一并检查服务端冲突。</p>'
      return
    }
    if (personalConflictState === 'loading') {
      target.innerHTML = '<p class="ct-muted">正在检查当前学号的课表冲突…</p>'
      return
    }
    if (personalConflictState === 'unavailable' || !personalConflicts || personalConflictsStudent !== currentStudent()) {
      target.innerHTML = '<p class="ct-muted">暂时无法读取服务端冲突结果，无法确认是否存在冲突。</p>'
      return
    }
    if (personalConflicts.conflict_count === 0) {
      target.innerHTML = '<p class="ct-no-overlap">当前学期课表无冲突。</p>'
      return
    }
    const conflicts = personalConflicts.conflicts
    const details = conflicts.length ? `<ul class="ct-conflict-list">${conflicts.map((conflict) => {
      const weekday = days[conflict.weekday - 1] ?? `星期${clean(conflict.weekday)}`
      const courses = conflict.courses.length ? `<div class="ct-conflict-courses">${conflict.courses.map((course, index) => `<article class="ct-conflict-course">
        <strong>课程 ${index + 1}：${clean(course.title)}</strong>
        <span>完整时段：<time>${clean(course.start)}–${clean(course.end)}</time></span>
        <span>地点：${clean(course.location || '未提供地点')}</span>
      </article>`).join('')}</div>` : '<p class="ct-muted">服务端未返回涉及课程的详细信息。</p>'
      return `<li class="ct-conflict-item"><p class="ct-conflict-date"><time datetime="${clean(conflict.date)}">${clean(conflict.date)}</time> · ${clean(weekday)}</p>
        <p class="ct-conflict-overlap">重叠时间：<strong><time>${clean(conflict.overlap_start)}–${clean(conflict.overlap_end)}</time></strong></p>${courses}</li>`
    }).join('')}</ul>` : '<p class="ct-muted">服务端报告了冲突，但没有返回冲突详情。</p>'
    target.innerHTML = `<p class="ct-overlap-warning"><strong>发现 ${clean(personalConflicts.conflict_count)} 组课程时间冲突</strong></p>${details}`
  }
  const weekDescription = (course: CourseCalendarCourse) => {
    if (course.week_parity === 'odd') return '单周'
    if (course.week_parity === 'even') return '双周'
    const teachingWeeks = course.teaching_weeks?.trim()
    if (teachingWeeks) return `第 ${teachingWeeks.replace(/\s*[,，、]\s*/g, '、')} 周`
    return '每个教学周'
  }
  const adjustmentDescription = (adjustment: CourseCalendarAdjustment) => {
    const title = adjustment.title || adjustment.course || '课程安排'
    const action = ({ cancel: '停课', cancelled: '停课', canceled: '停课', move: '调课', rescheduled: '调课', add: '补课' } as Record<string, string>)[adjustment.action] ?? adjustment.action
    const time = adjustment.start && adjustment.end ? ` · ${adjustment.start}–${adjustment.end}` : ''
    const room = [adjustment.building, adjustment.classroom].filter(Boolean).join(' ')
    const date = adjustment.original_date && adjustment.original_date !== adjustment.date
      ? `${clean(adjustment.original_date)} → ${clean(adjustment.date)}`
      : clean(adjustment.date)
    return `<li><time>${date}</time><strong>${clean(title)}</strong><span>${clean(action)}${clean(time)}${room ? ` · ${clean(room)}` : ''}${adjustment.reason ? ` · ${clean(adjustment.reason)}` : ''}</span></li>`
  }
  const renderPersonalCalendar = (calendar: CourseCalendar | null) => {
    find('ct-personal-semester').textContent = calendar
      ? `学期 ${calendar.semester.start} 至 ${calendar.semester.end} · 时区 ${calendar.semester.time_zone}`
      : '尚未设置当前学期课表；考试安排仍可在此查看。'
    const courseTarget = find('ct-personal-courses')
    courseTarget.innerHTML = calendar?.courses.length ? `<div class="ct-source-course-list">${calendar.courses.map((course) => {
      const room = [course.building, course.classroom].filter(Boolean).join(' ')
      return `<article class="ct-source-course" data-ct-course-name="${clean(course.title)}" tabindex="-1"><strong>${clean(course.title)}</strong><span>${days[course.weekday - 1] ?? `星期${course.weekday}`} · ${clean(course.start)}–${clean(course.end)}</span><span>${clean(room || '未填写地点')} · ${clean(weekDescription(course))}</span><div class="ct-source-course-actions"><button type="button" class="ct-secondary" data-ct-course-files="${clean(course.title)}">课程资料</button><button type="button" class="ct-secondary" data-course-notes-for="${clean(course.title)}">课程笔记</button><button type="button" class="ct-secondary" data-ct-grade-plan="${clean(course.title)}">成绩目标</button></div></article>`
    }).join('')}</div>` : `<p class="ct-muted">${calendar ? '当前学期没有可导出的课程。' : '当前没有可显示的个人课表。'}</p>`
    const adjustmentTarget = find('ct-personal-adjustments')
    adjustmentTarget.innerHTML = calendar?.adjustments.length
      ? `<h4>停课与调课记录</h4><ul class="ct-source-adjustments">${calendar.adjustments.map(adjustmentDescription).join('')}</ul>`
      : calendar ? '<p class="ct-muted">当前学期没有停课或调课记录。</p>' : ''
    const examTarget = find('ct-personal-exams')
    const sortedExams = [...personalExams].sort((first, second) => first.date.localeCompare(second.date) || first.start.localeCompare(second.start))
    examTarget.innerHTML = `<section aria-labelledby="ct-personal-exams-title"><h4 id="ct-personal-exams-title">个人考试安排</h4>${sortedExams.length
      ? `<ul class="ct-source-adjustments">${sortedExams.map((exam) => `<li data-calendar-exam><time>${clean(exam.date)} · ${clean(exam.start)}</time><strong>${clean(exam.title)}</strong><span>${clean(exam.location)}${exam.course ? ` · ${clean(exam.course)}` : ''}${exam.notes ? ` · ${clean(exam.notes)}` : ''}</span></li>`).join('')}</ul>`
      : '<p class="ct-muted">暂无考试安排。</p>'}</section>`
    const courseworkTarget = find('ct-personal-coursework')
    const recentCoursework = (personalCourseworkStudent === currentStudent() ? personalCoursework : [])
      .filter((item) => !item.completed && ['today', 'upcoming', 'overdue'].includes(item.due_group))
      .sort((first, second) => first.due_at.localeCompare(second.due_at))
    courseworkTarget.innerHTML = `<section aria-labelledby="ct-personal-coursework-title"><h4 id="ct-personal-coursework-title">近期作业截止</h4>${recentCoursework.length
      ? `<div class="ct-coursework-list">${recentCoursework.map((item) => `<details class="ct-coursework-item" data-calendar-coursework data-coursework-title="${clean(item.title)}">
          <summary class="ct-coursework-summary" data-coursework-detail><strong>${clean(item.title)}</strong><time class="ct-coursework-deadline" data-coursework-deadline>${clean(formatCourseworkDeadline(item.due_at))}</time></summary>
          <div class="ct-coursework-detail" data-coursework-details><p><strong>课程：</strong>${clean(item.course)}</p><p><strong>状态：</strong>${item.due_group === 'overdue' ? '未完成 · 已逾期' : '未完成'}</p>${courseworkProgressMarkup(item)}${item.notes ? `<p>${clean(item.notes)}</p>` : ''}${safeSubmitUrl(item.submit_url) ? `<p><a href="${clean(safeSubmitUrl(item.submit_url))}" target="_blank" rel="noopener noreferrer">打开提交链接 ↗</a></p>` : ''}</div>
        </details>`).join('')}</div>`
      : '<p class="ct-muted">暂无近期未完成作业。</p>'}</section>`
    find('ct-personal-content').removeAttribute('hidden')
  }
  const weeklyKey = (studentId: string, week: number) => `${studentId}\u0000${week}`
  const renderWeeklyConflictReport = (
    studentId: string,
    week: number,
  ) => {
    const key = weeklyKey(studentId, week)
    const result = weeklyConflictCache.get(key)
    if (!result) {
      const loading = weeklyConflictLoadingKey === key
      const error = weeklyConflictError?.key === key ? weeklyConflictError.message : ''
      const message = isOffline
        ? '离线模式不提供服务端冲突检查；本周冲突情况未知。'
        : loading
          ? `正在检查第 ${week} 周课程冲突…`
          : error
            ? `暂时无法读取本周冲突结果：${clean(error)}`
            : '选择教学周后将自动检查该周冲突。'
      return `<section class="ct-week-conflicts"><h5>第 ${week} 周冲突检查</h5><p class="ct-muted">${message}</p></section>`
    }
    if (result.conflicts.length) {
      const details = `<ul class="ct-week-conflict-list">${result.conflicts.map((conflict) => {
        const weekday = days[conflict.weekday - 1] ?? `星期${clean(conflict.weekday)}`
        const courses = conflict.courses.length
          ? `<ul class="ct-week-conflict-courses">${conflict.courses.map((course) => `<li><strong>${clean(course.title)}</strong><span>完整时段：${clean(course.start)}–${clean(course.end)}</span><span>地点：${clean(course.location || '未提供地点')}</span></li>`).join('')}</ul>`
          : '<p class="ct-muted">服务端未返回涉及课程的详细信息。</p>'
        return `<li><p><time datetime="${clean(conflict.date)}">${clean(conflict.date)}</time> · ${clean(weekday)}</p><p>重叠时段：<strong>${clean(conflict.overlap_start)}–${clean(conflict.overlap_end)}</strong></p>${courses}</li>`
      }).join('')}</ul>`
      return `<section class="ct-week-conflicts"><h5>第 ${week} 周冲突检查</h5><p class="ct-overlap-warning"><strong>发现 ${result.conflict_count} 组冲突</strong></p>${details}</section>`
    }
    const message = result.course_count
      ? `本周有 ${result.course_count} 项课程安排，未发现课程时间冲突。`
      : '本周无课，且未发现课程时间冲突。'
    return `<section class="ct-week-conflicts"><h5>第 ${week} 周冲突检查</h5><p class="ct-no-overlap">${message}</p></section>`
  }
  const renderWeekExport = () => {
    const selector = find<HTMLSelectElement>('ct-server-week')
    const previewButton = find<HTMLButtonElement>('ct-week-preview-button')
    const downloadButton = find<HTMLButtonElement>('ct-week-download')
    const copyButton = find<HTMLButtonElement>('ct-week-report-copy')
    const status = find('ct-week-preview-status')
    const conflictStatus = find('ct-week-conflict-status')
    const reportStatus = find('ct-week-report-status')
    const target = find('ct-week-preview-events')
    const studentId = currentStudent()
    const calendar = serverCalendar && serverCalendarStudent === studentId ? serverCalendar : null
    const canRead = Boolean(calendar && !isOffline)
    if (!calendar) {
      selector.innerHTML = ''
      selector.disabled = true
      previewButton.disabled = true
      downloadButton.disabled = true
      copyButton.disabled = true
      target.innerHTML = ''
      conflictStatus.innerHTML = ''
      reportStatus.innerHTML = ''
      status.innerHTML = `<p class="ct-muted">${isOffline ? '离线模式下不能读取服务端个人课表。' : '读取服务端个人课表后可按周预览。'}</p>`
      return
    }
    const count = teachingWeekCount(calendar.semester.start, calendar.semester.end)
    if (count < 1) {
      selector.innerHTML = ''
      selector.disabled = true
      previewButton.disabled = true
      downloadButton.disabled = true
      copyButton.disabled = true
      status.innerHTML = '<p class="ct-notice ct-error">服务端返回的学期日期无效，无法选择教学周。</p>'
      target.innerHTML = ''
      conflictStatus.innerHTML = ''
      reportStatus.innerHTML = ''
      return
    }
    const previousWeek = Number(selector.value)
    const selectedWeek = previousWeek >= 1 && previousWeek <= count
      ? previousWeek
      : state.week >= 1 && state.week <= count ? state.week : 1
    selector.innerHTML = Array.from({ length: count }, (_, index) =>
      `<option value="${index + 1}" ${selectedWeek === index + 1 ? 'selected' : ''}>第 ${index + 1} 周</option>`,
    ).join('')
    selector.disabled = !canRead
    const week = Number(selector.value)
    const range = teachingWeekRange(calendar.semester.start, calendar.semester.end, week)
    const key = weeklyKey(studentId, week)
    const cached = weeklyPreviewCache.get(key)
    const loading = weeklyLoadingKey === key
    const error = weeklyError?.key === key ? weeklyError.message : ''
    const conflictResult = weeklyConflictCache.get(key)
    previewButton.disabled = !canRead || !range || loading
    downloadButton.disabled = !cached || !range || cached.key !== key
    copyButton.disabled = !conflictResult
    conflictStatus.innerHTML = range ? renderWeeklyConflictReport(studentId, week) : ''
    target.innerHTML = ''
    if (!range) {
      status.innerHTML = '<p class="ct-notice ct-error">所选周次超出当前学期范围。</p>'
      return
    }
    const timeZone = cached?.events[0]?.timeZone ?? calendar.semester.time_zone
    const summary = `<p class="ct-week-preview-summary">第 ${week} 周 · ${range.start} 至 ${range.end} · 时区 ${clean(timeZone)}</p>`
    if (loading) {
      status.innerHTML = `${summary}<p class="ct-muted">正在读取第 ${week} 周课程…</p>`
      return
    }
    if (error) {
      status.innerHTML = `${summary}<p class="ct-notice ct-error">${clean(error)}</p>`
      return
    }
    if (!cached) {
      status.innerHTML = `${summary}<p class="ct-muted">点击“预览所选周”读取服务端课程安排。</p>`
      return
    }
    status.innerHTML = `${summary}<p class="ct-notice">共 ${cached.events.length} 项课程安排。</p>`
    target.innerHTML = cached.events.length
      ? `<ul class="ct-week-preview-list">${cached.events.map((event) => `<li><time>${clean(event.start)}–${clean(event.end)}</time><strong>${clean(event.title)}</strong><span>地点：${clean(event.location || '未提供地点')}</span></li>`).join('')}</ul>`
      : '<p class="ct-notice">所选日期范围内没有可导出的课程。</p>'
  }
  const clearWeeklyPreview = () => {
    weeklyCalendarRequest += 1
    weeklyConflictRequest += 1
    weeklyPreviewCache.clear()
    weeklyConflictCache.clear()
    weeklyLoadingKey = ''
    weeklyConflictLoadingKey = ''
    weeklyError = null
    weeklyConflictError = null
  }
  const loadWeeklyCalendar = async () => {
    const requestId = ++weeklyCalendarRequest
    const selector = find<HTMLSelectElement>('ct-server-week')
    const studentId = currentStudent()
    const calendar = serverCalendar && serverCalendarStudent === studentId ? serverCalendar : null
    const week = Number(selector.value)
    const range = calendar ? teachingWeekRange(calendar.semester.start, calendar.semester.end, week) : null
    const key = weeklyKey(studentId, week)
    const cached = weeklyPreviewCache.get(key)
    weeklyLoadingKey = ''
    if (!calendar || !range || isOffline) {
      renderWeekExport()
      return
    }
    if (cached) {
      weeklyError = null
      renderWeekExport()
      return
    }
    weeklyLoadingKey = key
    weeklyError = null
    renderWeekExport()
    try {
      const ics = await getCourseCalendarWeek(studentId, week)
      if (requestId !== weeklyCalendarRequest || studentId !== currentStudent() || Number(selector.value) !== week) return
      const events = parseWeeklyCalendar(ics, range)
      weeklyPreviewCache.set(key, { key, studentId, week, range, ics, events })
      weeklyLoadingKey = ''
      weeklyError = null
    } catch (error) {
      if (requestId !== weeklyCalendarRequest || studentId !== currentStudent() || Number(selector.value) !== week) return
      weeklyLoadingKey = ''
      weeklyError = { key, message: error instanceof Error ? error.message : '无法读取所选周课程。' }
    }
    renderWeekExport()
  }
  const loadWeeklyConflicts = async () => {
    const requestId = ++weeklyConflictRequest
    const selector = find<HTMLSelectElement>('ct-server-week')
    const studentId = currentStudent()
    const calendar = serverCalendar && serverCalendarStudent === studentId ? serverCalendar : null
    const week = Number(selector.value)
    const range = calendar ? teachingWeekRange(calendar.semester.start, calendar.semester.end, week) : null
    const key = weeklyKey(studentId, week)
    weeklyConflictLoadingKey = ''
    if (!calendar || !range || isOffline) {
      renderWeekExport()
      return
    }
    if (weeklyConflictCache.has(key)) {
      weeklyConflictError = null
      renderWeekExport()
      return
    }
    weeklyConflictLoadingKey = key
    weeklyConflictError = null
    renderWeekExport()
    try {
      const result = await getCourseCalendarConflicts(studentId, week)
      if (requestId !== weeklyConflictRequest || studentId !== currentStudent() || Number(selector.value) !== week) return
      weeklyConflictCache.set(key, result)
      weeklyConflictLoadingKey = ''
      weeklyConflictError = null
    } catch (error) {
      if (requestId !== weeklyConflictRequest || studentId !== currentStudent() || Number(selector.value) !== week) return
      weeklyConflictLoadingKey = ''
      weeklyConflictError = { key, message: error instanceof Error ? error.message : '无法读取所选周的冲突结果。' }
    }
    renderWeekExport()
  }
  const weeklyReportText = (week: number, result: CourseCalendarWeeklyConflicts) => {
    const lines = [`课程冲突周报`, `教学周：第 ${week} 周`, `日期范围：${result.week_start} 至 ${result.week_end}`]
    if (!result.conflicts.length) {
      lines.push(result.course_count ? `冲突状态：本周有 ${result.course_count} 项课程安排，未发现冲突` : '冲突状态：本周无课，未发现冲突')
    } else {
      lines.push(`冲突状态：发现 ${result.conflict_count} 组冲突`)
      for (const conflict of result.conflicts) {
        const weekday = days[conflict.weekday - 1] ?? `星期${conflict.weekday}`
        lines.push('', `${conflict.date} · ${weekday}`, `重叠时段：${conflict.overlap_start}–${conflict.overlap_end}`)
        for (const course of conflict.courses) {
          lines.push(`- ${course.title}：${course.start}–${course.end}，地点：${course.location || '未提供地点'}`)
        }
        if (!conflict.courses.length) lines.push('- 服务端未返回涉及课程的详细信息')
      }
    }
    return lines.join('\n')
  }
  const copyWeeklyReport = async () => {
    const selector = find<HTMLSelectElement>('ct-server-week')
    const studentId = currentStudent()
    const week = Number(selector.value)
    const key = weeklyKey(studentId, week)
    const result = weeklyConflictCache.get(key)
    const status = find('ct-week-report-status')
    if (!result) return
    const report = weeklyReportText(week, result)
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(report)
      } else {
        const textarea = document.createElement('textarea')
        textarea.value = report
        textarea.setAttribute('readonly', '')
        textarea.style.position = 'fixed'
        textarea.style.opacity = '0'
        document.body.append(textarea)
        textarea.select()
        const copied = document.execCommand('copy')
        textarea.remove()
        if (!copied) throw new Error('浏览器未能访问剪贴板。')
      }
      status.innerHTML = '<p class="ct-notice">中文周报已复制。</p>'
    } catch (error) {
      status.innerHTML = `<p class="ct-notice ct-error">${clean(error instanceof Error ? error.message : '复制周报失败。')}</p>`
    }
  }
  const downloadWeeklyCalendar = () => {
    const selector = find<HTMLSelectElement>('ct-server-week')
    const studentId = currentStudent()
    const week = Number(selector.value)
    const cached = weeklyPreviewCache.get(weeklyKey(studentId, week))
    if (!cached) return
    const url = URL.createObjectURL(new Blob([cached.ics], { type: 'text/calendar;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `course-week-${week}.ics`
    anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const renderPersonalPreview = () => {
    const hasCalendar = Boolean(serverCalendar && serverCalendarStudent === currentStudent())
    const hasExams = personalExamsStudent === currentStudent()
    const hasCoursework = personalCourseworkStudent === currentStudent()
    if (hasCalendar || hasExams || hasCoursework) {
      renderPersonalCalendar(hasCalendar ? serverCalendar : null)
    } else {
      find('ct-personal-content').setAttribute('hidden', '')
    }
    renderPersonalExportButtons()
    renderWeekExport()
  }
  const loadPersonalCalendar = async () => {
    const requestId = ++personalCalendarRequest
    const studentId = currentStudent()
    invalidatePersonalCalendarPreview()
    clearWeeklyPreview()
    serverCalendar = null
    serverCalendarStudent = ''
    personalConflicts = null
    personalConflictsStudent = ''
    personalConflictState = isOffline ? 'offline' : 'loading'
    personalExams = []
    personalExamsStudent = ''
    personalCoursework = []
    personalCourseworkStudent = ''
    renderPersonalPreview()
    renderPersonalConflicts()
    if (isOffline) {
      personalStatus('正在读取此浏览器保存的考试和作业安排…')
      const [examsResult, courseworkResult] = await Promise.allSettled([
        listExamItinerary(studentId), listCoursework(studentId, '', browserZone),
      ])
      if (requestId !== personalCalendarRequest) return
      if (examsResult.status === 'fulfilled') {
        personalExams = examsResult.value.items
        personalExamsStudent = studentId
      }
      if (courseworkResult.status === 'fulfilled') {
        personalCoursework = courseworkResult.value.items
        personalCourseworkStudent = studentId
      }
      renderPersonalPreview()
      const failed = [examsResult, courseworkResult].some((result) => result.status === 'rejected')
      personalStatus(failed
        ? '部分本地安排读取失败。'
        : `已读取 ${personalExams.length} 场本地考试和 ${personalCoursework.length} 项作业安排。`, failed)
      return
    }
    personalStatus('正在读取个人课表…')
    const [calendarResult, conflictsResult, examsResult, courseworkResult] = await Promise.allSettled([
      getCourseCalendar(studentId), getCourseCalendarConflicts(studentId), listExamItinerary(studentId), listCoursework(studentId, '', browserZone),
    ])
    if (requestId !== personalCalendarRequest) return
    if (calendarResult.status === 'fulfilled') {
      serverCalendar = calendarResult.value
      serverCalendarStudent = studentId
    }
    if (conflictsResult.status === 'fulfilled') {
      personalConflicts = conflictsResult.value
      personalConflictsStudent = studentId
      personalConflictState = 'loaded'
    } else {
      personalConflictState = 'unavailable'
    }
    if (examsResult.status === 'fulfilled') {
      personalExams = examsResult.value.items
      personalExamsStudent = studentId
    }
    if (courseworkResult.status === 'fulfilled') {
      personalCoursework = courseworkResult.value.items
      personalCourseworkStudent = studentId
    }
    renderPersonalPreview()
    renderPersonalConflicts()
    if (serverCalendarStudent === studentId) {
      void loadWeeklyCalendar()
      void loadWeeklyConflicts()
    }
    const failures = [
      calendarResult.status === 'rejected' ? '个人课表读取失败。' : '',
      conflictsResult.status === 'rejected' ? '课表冲突读取失败。' : '',
      examsResult.status === 'rejected' ? '个人考试安排读取失败。' : '',
      courseworkResult.status === 'rejected' ? '个人作业读取失败。' : '',
    ].filter(Boolean)
    if (failures.length) {
      personalStatus(`${failures.join(' ')}${personalCourseworkStudent === studentId ? ` 仍可查看 ${personalCoursework.length} 项作业。` : ''}`, true)
    } else {
      const courseCount = calendarResult.status === 'fulfilled' ? calendarResult.value.courses.length : 0
      personalStatus(`已读取当前学期 ${courseCount} 门课程、${personalExams.length} 场考试和 ${personalCoursework.length} 项作业。`)
    }
  }
  find<HTMLButtonElement>('ct-conflicts-refresh').addEventListener('click', () => void loadPersonalCalendar())
  find<HTMLSelectElement>('ct-server-week').addEventListener('change', () => {
    find('ct-week-report-status').innerHTML = ''
    void loadWeeklyCalendar()
    void loadWeeklyConflicts()
  })
  find<HTMLButtonElement>('ct-week-preview-button').addEventListener('click', () => {
    void loadWeeklyCalendar()
    void loadWeeklyConflicts()
  })
  find<HTMLButtonElement>('ct-week-download').addEventListener('click', downloadWeeklyCalendar)
  find<HTMLButtonElement>('ct-week-report-copy').addEventListener('click', () => void copyWeeklyReport())
  const escapeStatus = (message: string, error = false) => {
    const target = find('ct-import-status')
    target.innerHTML = `<p class="ct-notice${error ? ' ct-error' : ''}">${clean(message)}</p>`
  }
  const save = () => {
    try { localStorage.setItem(storageKey, JSON.stringify(state)) } catch { /* Keep this session usable if storage is full. */ }
  }
  const setOptions = () => {
    const form = optionForm
    ;(form.elements.namedItem('termStart') as HTMLInputElement).value = state.options.termStart
    ;(form.elements.namedItem('termEnd') as HTMLInputElement).value = state.options.termEnd
    ;(form.elements.namedItem('teachingWeeks') as HTMLInputElement).value = String(state.options.teachingWeeks)
    ;(form.elements.namedItem('timeZone') as HTMLSelectElement).value = state.options.timeZone
    if (!(form.elements.namedItem('timeZone') as HTMLSelectElement).value) {
      const select = form.elements.namedItem('timeZone') as HTMLSelectElement
      const custom = document.createElement('option')
      custom.value = state.options.timeZone
      custom.textContent = state.options.timeZone
      select.add(custom)
      select.value = state.options.timeZone
    }
  }
  const occurrences = (): CalendarOccurrence[] => {
    if (!state.meetings.length) return []
    const excluded = new Set(state.exclusions.map(({ date }) => date))
    return expandSemester(state.meetings, state.options).filter(({ date }) => !excluded.has(date))
  }
  const studyDatesForWeek = (week: number): string[] => {
    if (!Number.isInteger(week) || week < 1 || week > state.options.teachingWeeks) return []
    const monday = addDays(weekStart(state.options.termStart), (week - 1) * 7)
    return days.map((_day, index) => addDays(monday, index))
      .filter((date) => date >= state.options.termStart && date <= state.options.termEnd)
  }
  const renderStudyResults = () => {
    const target = find('ct-study-results')
    if (!studySearchStarted) return
    const date = find<HTMLSelectElement>('ct-study-date').value
    if (!date) {
      target.innerHTML = '<p class="ct-notice ct-error">所选教学周没有处于学期范围内的日期，请检查学期设置。</p>'
      return
    }
    const hasActualSchedule = state.meetings.some(({ start, end }) => validTime(start) && validTime(end) && start < end)
    if (!state.meetings.length || !hasActualSchedule) {
      target.innerHTML = '<p class="ct-notice ct-error">尚无可用的本地课程时间，不能将整段时间视为自习空档。请先导入或添加课程，并填写实际开始与结束时间（HH:mm）。</p>'
      return
    }
    const dateEvents = occurrences().filter((event) => event.date === date)
    if (dateEvents.some(({ start, end }) => !validTime(start) || !validTime(end) || start >= end)) {
      target.innerHTML = '<p class="ct-notice ct-error">本日有课程缺少有效的开始或结束时间，请先在课程列表中补全实际 HH:mm 时间；补全前不会推算自习空档。</p>'
      return
    }
    const rangeStart = find<HTMLInputElement>('ct-study-start').value
    const rangeEnd = find<HTMLInputElement>('ct-study-end').value
    const minimumMinutes = Number(find<HTMLInputElement>('ct-study-minutes').value)
    if (!validTime(rangeStart) || !validTime(rangeEnd) || rangeEnd <= rangeStart) {
      target.innerHTML = '<p class="ct-notice ct-error">请填写有效的查询开始和结束时间，并确保结束时间晚于开始时间。</p>'
      return
    }
    if (!Number.isInteger(minimumMinutes) || minimumMinutes < 1) {
      target.innerHTML = '<p class="ct-notice ct-error">最短时长须为大于 0 的整数分钟。</p>'
      return
    }
    try {
      const slots = findFreeStudySlots(dateEvents, date, rangeStart, rangeEnd, minimumMinutes)
      const summary = `<p class="ct-study-summary">${clean(date)} · ${clean(rangeStart)}–${clean(rangeEnd)} · 最短 ${minimumMinutes} 分钟</p>`
      target.innerHTML = slots.length
        ? `${summary}<ul class="ct-study-slot-list">${slots.map(({ start, end, durationMinutes }) => `<li><strong>${clean(start)}–${clean(end)}</strong><span>共 ${durationMinutes} 分钟</span></li>`).join('')}</ul>`
        : `${summary}<p class="ct-muted">此日期和范围内没有达到最短时长的课表空档。</p>`
    } catch {
      target.innerHTML = '<p class="ct-notice ct-error">无法查询自习时段，请检查课程时间和查询范围。</p>'
    }
  }
  const renderStudyDateOptions = () => {
    const dateSelect = find<HTMLSelectElement>('ct-study-date')
    const dates = studyDatesForWeek(state.week)
    if (!dates.includes(selectedStudyDate)) selectedStudyDate = dates[0] ?? ''
    dateSelect.innerHTML = dates.length
      ? dates.map((date) => {
        const weekday = Number(new Date(`${date}T00:00:00Z`).getUTCDay() || 7)
        return `<option value="${date}" ${date === selectedStudyDate ? 'selected' : ''}>${days[weekday - 1]} · ${date}</option>`
      }).join('')
      : '<option value="">所选教学周无学期内日期</option>'
    dateSelect.disabled = dates.length === 0
    if (studySearchStarted) renderStudyResults()
  }
  const renderExclusions = () => {
    const target = find('ct-exclusions')
    target.innerHTML = state.exclusions.length ? `<ul class="ct-exclusion-list">${state.exclusions.slice().sort((a, b) => a.date.localeCompare(b.date)).map(({ date, reason }) =>
      `<li><time>${clean(date)}</time><span>${clean(reason)}</span><button type="button" class="ct-secondary" data-ct-restore="${clean(date)}">恢复课程</button></li>`,
    ).join('')}</ul>` : '<p class="ct-muted">没有设置例外日期。</p>'
  }
  const renderClasses = () => {
    const target = find('ct-class-list')
    if (!state.meetings.length) {
      target.innerHTML = '<p class="ct-muted">尚未导入或添加课程。</p>'
      return
    }
    const ordered = state.meetings.slice().sort((a, b) => a.weekday - b.weekday || a.start.localeCompare(b.start))
    target.innerHTML = `<div class="ct-meeting-list">${ordered.map((meeting) => `<article class="ct-meeting">
      <div><strong>${clean(meeting.course)}</strong><p>${days[meeting.weekday - 1]} · ${clean(meeting.start)}–${clean(meeting.end)} · ${clean(meeting.room || '未填写教室')}</p>
        <small>${meeting.parity === 'odd' ? '单周' : meeting.parity === 'even' ? '双周' : meeting.weeks ? `第 ${meeting.weeks.join(', ')} 周` : '每个教学周'}</small></div>
      <div class="ct-row-actions"><button type="button" class="ct-secondary" data-ct-edit="${clean(meeting.id)}">修改</button><button type="button" class="ct-secondary" data-ct-delete="${clean(meeting.id)}">删除</button></div>
    </article>`).join('')}</div>`
  }
  const overlapPairs = (items: CalendarOccurrence[]) => {
    const sorted = items.slice().sort((a, b) => a.date.localeCompare(b.date) || a.start.localeCompare(b.start))
    const pairs: { first: CalendarOccurrence; second: CalendarOccurrence }[] = []
    for (let index = 0; index < sorted.length; index += 1) {
      for (let next = index + 1; next < sorted.length && sorted[next].date === sorted[index].date; next += 1) {
        if (sorted[next].start < sorted[index].end && sorted[next].end > sorted[index].start) {
          pairs.push({ first: sorted[index], second: sorted[next] })
        }
      }
    }
    return pairs
  }
  const eventHtml = (event: CalendarOccurrence) => `<article class="ct-event">
    <div class="ct-event-main"><strong>${clean(event.course)}</strong><time>${clean(event.start)}–${clean(event.end)}</time><span>${clean(event.room || '未填写教室')}</span></div>
    <small>第 ${event.week} 周 · ${days[event.weekday - 1]}</small>
    <button type="button" class="ct-secondary" data-ct-skip="${clean(event.date)}">跳过此日</button>
  </article>`
  const renderCalendar = () => {
    const target = find('ct-calendar')
    const all = occurrences()
    const selected = all.filter((event) => event.week === state.week)
    const overlaps = overlapPairs(all)
    const overlapTarget = find('ct-overlaps')
    overlapTarget.innerHTML = overlaps.length
      ? `<p class="ct-overlap-warning"><strong>发现 ${overlaps.length} 组时间重叠</strong><span>${overlaps.slice(0, 4).map(({ first, second }) => `${clean(first.date)}：${clean(first.course)} 与 ${clean(second.course)}`).join('；')}${overlaps.length > 4 ? '；…' : ''}</span></p>`
      : '<p class="ct-no-overlap">当前课程没有时间重叠。</p>'
    find('ct-boundaries').textContent = `学期 ${state.options.termStart} 至 ${state.options.termEnd} · ${state.options.teachingWeeks} 个教学周 · ${state.options.timeZone}`
    root.querySelector<HTMLButtonElement>('[data-ct-view="week"]')!.setAttribute('aria-pressed', String(state.view === 'week'))
    root.querySelector<HTMLButtonElement>('[data-ct-view="agenda"]')!.setAttribute('aria-pressed', String(state.view === 'agenda'))
    find('ct-week-label').hidden = state.view !== 'week'
    find<HTMLSelectElement>('ct-week').innerHTML = Array.from({ length: state.options.teachingWeeks }, (_, index) =>
      `<option value="${index + 1}" ${state.week === index + 1 ? 'selected' : ''}>第 ${index + 1} 周</option>`,
    ).join('')
    renderStudyDateOptions()
    if (!state.meetings.length) {
      target.innerHTML = '<p class="ct-muted">导入或添加课程后，这里会显示完整学期的每周课表和日程。</p>'
      return
    }
    if (state.view === 'agenda') {
      target.innerHTML = all.length ? `<div class="ct-agenda">${all.map((event) => `<section class="ct-agenda-day"><h4>${clean(event.date)} <small>第 ${event.week} 周 · ${days[event.weekday - 1]}</small></h4>${eventHtml(event)}</section>`).join('')}</div>` : '<p class="ct-muted">当前没有可导出的课程日期。</p>'
      return
    }
    const firstMonday = weekStart(state.options.termStart)
    const monday = addDays(firstMonday, (state.week - 1) * 7)
    target.innerHTML = `<div class="ct-week-grid">${days.map((day, index) => {
      const date = addDays(monday, index)
      const dayEvents = selected.filter((event) => event.date === date)
      const exclusion = state.exclusions.find((item) => item.date === date)
      return `<section class="ct-week-day${exclusion ? ' ct-excluded-day' : ''}"><h4>${day}<small>${date}</small></h4>
        ${exclusion ? `<p class="ct-excluded-label">${clean(exclusion.reason)}</p>` : ''}
        ${dayEvents.length ? dayEvents.map(eventHtml).join('') : '<p class="ct-empty-day">没有课程</p>'}
      </section>`
    }).join('')}</div>`
  }
  const render = () => { renderExclusions(); renderClasses(); renderCalendar(); renderPersonalPreview() }

  root.querySelector<HTMLAnchorElement>('.ct-template')!.href = `data:text/csv;charset=utf-8,${encodeURIComponent(template)}`
  setOptions()
  ;(find<HTMLFormElement>('ct-exclusion-form').elements.namedItem('date') as HTMLInputElement).value = state.options.termStart
  find<HTMLInputElement>('ct-file').addEventListener('change', async (event) => {
    const file = (event.target as HTMLInputElement).files?.[0]
    if (!file) return
    try {
      csvRows = parseCsv(await file.text())
      const headers = csvRows[0]
      const normalized = (header: string) => header.toLowerCase().replace(/[\s_-]/g, '')
      find('ct-mapping').innerHTML = (Object.keys(labels) as (keyof ColumnMapping)[]).map((key) => {
        const match = headers.find((header) => aliases[key].includes(normalized(header)))
        const options = headers.map((header) => `<option value="${clean(header)}" ${header === match ? 'selected' : ''}>${clean(header)}</option>`).join('')
        return `<label>${labels[key]}<select data-ct-column="${key}" ${key === 'weeks' ? '' : 'required'}>${key === 'weeks' ? '<option value="">不使用此列</option>' : ''}${options}</select></label>`
      }).join('')
      find<HTMLSelectElement>('ct-missing-weeks').addEventListener('change', (choiceEvent) => {
        const specified = (choiceEvent.target as HTMLSelectElement).value === 'specified'
        find('ct-missing-weeks-value-wrap').toggleAttribute('hidden', !specified)
      })
      find('ct-mapping-area').removeAttribute('hidden')
      escapeStatus(`已读取 ${csvRows.length - 1} 行课程，请确认列对应关系和学期设置。`)
    } catch (error) {
      csvRows = []
      find('ct-mapping-area').setAttribute('hidden', '')
      escapeStatus(error instanceof Error ? error.message : 'CSV 无法读取。', true)
    }
  })

  find<HTMLButtonElement>('ct-import').addEventListener('click', () => {
    if (!csvRows.length) return
    try {
      const mapping = {} as ColumnMapping
      for (const key of Object.keys(labels) as (keyof ColumnMapping)[]) {
        mapping[key] = root.querySelector<HTMLSelectElement>(`[data-ct-column="${key}"]`)!.value
      }
      const missingWeeksChoice = find<HTMLSelectElement>('ct-missing-weeks').value
      const missingWeeksValue = missingWeeksChoice === 'specified'
        ? find<HTMLInputElement>('ct-missing-weeks-value').value
        : ({ weekly: '每周', odd: '单周', even: '双周' }[missingWeeksChoice] ?? '')
      const options = readOptions(optionForm)
      validateSemesterOptions(options)
      const meetings = mapTimetableRows(csvRows, mapping, missingWeeksValue)
      expandSemester(meetings, options)
      state.meetings = meetings
      state.options = options
      state.exclusions = []
      state.week = 1
      state.view = 'week'
      save()
      render()
      escapeStatus(`已导入 ${meetings.length} 门课程并保存到此浏览器。`)
    } catch (error) {
      escapeStatus(error instanceof Error ? error.message : '请检查 CSV 和学期设置。', true)
    }
  })

  optionForm.addEventListener('submit', (event) => {
    event.preventDefault()
    try {
      const options = readOptions(optionForm)
      validateSemesterOptions(options)
      expandSemester(state.meetings, options)
      state.options = options
      state.week = Math.min(state.week, options.teachingWeeks)
      save()
      render()
      escapeStatus('学期设置已保存。')
    } catch (error) {
      escapeStatus(error instanceof Error ? error.message : '请检查学期设置。', true)
    }
  })

  classForm.addEventListener('submit', (event) => {
    event.preventDefault()
    const values = new FormData(classForm)
    const course = String(values.get('course') ?? '').trim()
    const start = String(values.get('start') ?? '')
    const end = String(values.get('end') ?? '')
    if (!course || !validTime(start) || !validTime(end) || start >= end) {
      escapeStatus('请填写课程名称，并确认结束时间晚于开始时间。', true)
      return
    }
    try {
      const id = String(values.get('id') ?? '')
      const meeting: CalendarMeeting = {
        id: id || makeId(), course, weekday: Number(values.get('weekday')), start, end,
        room: String(values.get('room') ?? '').trim(), ...parseWeeks(String(values.get('weeks') ?? '')),
      }
      const next = id ? state.meetings.map((item) => item.id === id ? meeting : item) : [...state.meetings, meeting]
      expandSemester(next, state.options)
      state.meetings = next
      save()
      classForm.reset()
      editingId = ''
      find('ct-class-save').textContent = '添加课程'
      find('ct-class-cancel').setAttribute('hidden', '')
      render()
      escapeStatus(id ? '课程已更新。' : '课程已添加。')
    } catch (error) {
      escapeStatus(error instanceof Error ? error.message : '课程无法保存。', true)
    }
  })
  find('ct-class-cancel').addEventListener('click', () => {
    classForm.reset()
    editingId = ''
    find('ct-class-save').textContent = '添加课程'
    find('ct-class-cancel').setAttribute('hidden', '')
  })

  find('ct-class-list').addEventListener('click', (event) => {
    const target = event.target as HTMLElement
    const edit = target.closest<HTMLButtonElement>('[data-ct-edit]')
    const remove = target.closest<HTMLButtonElement>('[data-ct-delete]')
    if (edit) {
      const meeting = state.meetings.find((item) => item.id === edit.dataset.ctEdit)
      if (!meeting) return
      editingId = meeting.id
      ;(classForm.elements.namedItem('id') as HTMLInputElement).value = meeting.id
      ;(classForm.elements.namedItem('course') as HTMLInputElement).value = meeting.course
      ;(classForm.elements.namedItem('weekday') as HTMLSelectElement).value = String(meeting.weekday)
      ;(classForm.elements.namedItem('start') as HTMLInputElement).value = meeting.start
      ;(classForm.elements.namedItem('end') as HTMLInputElement).value = meeting.end
      ;(classForm.elements.namedItem('room') as HTMLInputElement).value = meeting.room
      ;(classForm.elements.namedItem('weeks') as HTMLInputElement).value = meeting.parity ?? meeting.weeks?.join(',') ?? '每周'
      find('ct-class-save').textContent = '保存修改'
      find('ct-class-cancel').removeAttribute('hidden')
      ;(classForm.elements.namedItem('course') as HTMLInputElement).focus()
    } else if (remove) {
      state.meetings = state.meetings.filter((item) => item.id !== remove.dataset.ctDelete)
      if (editingId === remove.dataset.ctDelete) find('ct-class-cancel').click()
      save()
      render()
      if (!state.meetings.length && !serverCalendar) void loadPersonalCalendar()
    }
  })
  find('ct-personal-courses').addEventListener('click', (event) => {
    const target = event.target as HTMLElement
    const notesButton = target.closest<HTMLButtonElement>('[data-course-notes-for]')
    const notesCourse = notesButton?.dataset.courseNotesFor?.trim()
    if (notesCourse) {
      openCourseNotes(notesCourse)
      return
    }
    const filesButton = target.closest<HTMLButtonElement>('[data-ct-course-files]')
    const filesCourse = filesButton?.dataset.ctCourseFiles?.trim()
    if (filesCourse) {
      openCourseFiles(filesCourse)
      return
    }
    const gradeButton = target.closest<HTMLButtonElement>('[data-ct-grade-plan]')
    const gradeCourse = gradeButton?.dataset.ctGradePlan?.trim()
    if (gradeCourse) openGradePlan(gradeCourse)
  })

  find<HTMLFormElement>('ct-exclusion-form').addEventListener('submit', (event) => {
    event.preventDefault()
    const form = event.currentTarget as HTMLFormElement
    const values = new FormData(form)
    const date = String(values.get('date') ?? '')
    const reason = String(values.get('reason') ?? '').trim()
    if (!date || !reason) return
    state.exclusions = [...state.exclusions.filter((item) => item.date !== date), { date, reason }].sort((a, b) => a.date.localeCompare(b.date))
    save()
    form.reset()
    ;(form.elements.namedItem('date') as HTMLInputElement).value = state.options.termStart
    render()
  })
  find('ct-exclusions').addEventListener('click', (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-ct-restore]')
    if (!button) return
    state.exclusions = state.exclusions.filter(({ date }) => date !== button.dataset.ctRestore)
    save()
    render()
  })
  find('ct-calendar').addEventListener('click', (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-ct-skip]')
    if (!button) return
    const date = button.dataset.ctSkip!
    state.exclusions = [...state.exclusions.filter((item) => item.date !== date), { date, reason: '手动跳过' }]
    save()
    render()
  })
  root.querySelectorAll<HTMLButtonElement>('[data-ct-view]').forEach((button) => button.addEventListener('click', () => {
    state.view = button.dataset.ctView === 'agenda' ? 'agenda' : 'week'
    save()
    renderCalendar()
  }))
  find<HTMLSelectElement>('ct-week').addEventListener('change', (event) => {
    const currentDate = find<HTMLSelectElement>('ct-study-date').value
    const weekday = currentDate ? Number(new Date(`${currentDate}T00:00:00Z`).getUTCDay() || 7) : 1
    state.week = Number((event.currentTarget as HTMLSelectElement).value)
    const monday = addDays(weekStart(state.options.termStart), (state.week - 1) * 7)
    const matchingDate = addDays(monday, weekday - 1)
    const availableDates = studyDatesForWeek(state.week)
    selectedStudyDate = availableDates.includes(matchingDate) ? matchingDate : availableDates[0] ?? ''
    save()
    renderCalendar()
  })
  find<HTMLSelectElement>('ct-study-date').addEventListener('change', (event) => {
    selectedStudyDate = (event.currentTarget as HTMLSelectElement).value
    if (studySearchStarted) renderStudyResults()
  })
  find<HTMLFormElement>('ct-study-form').addEventListener('submit', (event) => {
    event.preventDefault()
    studySearchStarted = true
    renderStudyResults()
  })
  find<HTMLButtonElement>('ct-export').addEventListener('click', async () => {
    const studentId = currentStudent()
    const hasCalendar = Boolean(serverCalendar && serverCalendarStudent === studentId)
    const hasExams = personalExamsStudent === studentId
    if (!hasCalendar && !hasExams) {
      personalStatus('请先读取当前学号对应的课表与考试安排，再导出日历。', true)
      void loadPersonalCalendar()
      return
    }
    const status = find('ct-personal-export-status')
    const reminderMinutes = Number(find<HTMLSelectElement>('ct-reminder').value)
    const requestId = ++personalCalendarExportRequest
    const exams = hasExams ? personalExams : []
    personalCalendarPreview = null
    personalCalendarPreviewLoading = true
    status.innerHTML = '<p class="ct-notice">正在生成日历预览…</p>'
    renderPersonalExportButtons()
    try {
      const calendar = hasCalendar
        ? await exportCourseCalendar(studentId, reminderMinutes)
        : exportSemesterCalendar([], state.options)
      if (requestId !== personalCalendarExportRequest || studentId !== currentStudent()
        || reminderMinutes !== Number(find<HTMLSelectElement>('ct-reminder').value)) return
      const timeZone = hasCalendar && serverCalendar
        ? serverCalendar.semester.time_zone
        : state.options.timeZone
      const ics = appendExamEvents(calendar, exams, timeZone)
      const eventCount = ics.match(/^BEGIN:VEVENT\r?$/gm)?.length ?? 0
      const dates = hasCalendar && serverCalendar
        ? [serverCalendar.semester.start, serverCalendar.semester.end]
        : exams.map((exam) => exam.date).sort()
      const range = dates.length ? `${dates[0]} 至 ${dates[dates.length - 1]}` : '无事件日期'
      personalCalendarPreview = { studentId, reminderMinutes, ics, eventCount, range, timeZone }
      status.innerHTML = `<p class="ct-notice">已准备 ${eventCount} 项日历安排 · 日期范围 ${clean(range)} · 时区 ${clean(timeZone)} · 提醒设置为${reminderMinutes ? `提前 ${reminderMinutes} 分钟` : '不提醒'}。可确认后下载。</p>`
    } catch (error) {
      if (requestId === personalCalendarExportRequest) {
        status.innerHTML = `<p class="ct-notice ct-error">${clean(error instanceof Error ? error.message : '日历预览生成失败。')}</p>`
      }
    } finally {
      if (requestId === personalCalendarExportRequest) {
        personalCalendarPreviewLoading = false
        renderPersonalExportButtons()
      }
    }
  })
  find<HTMLButtonElement>('ct-export-download').addEventListener('click', () => {
    const preview = personalCalendarPreview
    if (!preview || preview.studentId !== currentStudent()
      || preview.reminderMinutes !== Number(find<HTMLSelectElement>('ct-reminder').value)) return
    const url = URL.createObjectURL(new Blob([preview.ics], { type: 'text/calendar;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = '个人课表.ics'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    find('ct-personal-export-status').innerHTML = `<p class="ct-notice">已下载 ${preview.eventCount} 项日历安排，日期范围 ${clean(preview.range)}，时区 ${clean(preview.timeZone)}。</p>`
  })
  find('ct-local-export').addEventListener('click', () => {
    try {
      const events = occurrences()
      if (!events.length) throw new Error('当前没有可导出的课程日期。')
      const calendar = exportSemesterCalendar(events, state.options)
      const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
      const link = document.createElement('a')
      link.href = url
      link.download = `class-timetable-${state.options.termStart}-${state.options.termEnd}.ics`
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      find('ct-local-export-status').innerHTML = `<p class="ct-notice">已下载 ${events.length} 个本地课程事件，时区为 ${clean(state.options.timeZone)}。</p>`
    } catch (error) {
      find('ct-local-export-status').innerHTML = `<p class="ct-notice ct-error">${clean(error instanceof Error ? error.message : '无法导出日历。')}</p>`
    }
  })

  render()
  renderPersonalConflicts()
  const studentInput = document.querySelector<HTMLInputElement>('#student')
  studentInput?.addEventListener('input', () => {
    invalidatePersonalCalendarPreview()
    clearWeeklyPreview()
    serverCalendar = null
    serverCalendarStudent = ''
    personalConflicts = null
    personalConflictsStudent = ''
    personalConflictState = isOffline ? 'offline' : 'waiting'
    personalExams = []
    personalExamsStudent = ''
    personalCoursework = []
    personalCourseworkStudent = ''
    personalCalendarRequest += 1
    find('ct-personal-content').setAttribute('hidden', '')
    renderPersonalConflicts()
    renderWeekExport()
    personalStatus('学号已更改，请读取对应课表。')
  })
  find<HTMLSelectElement>('ct-reminder').addEventListener('change', () => {
    invalidatePersonalCalendarPreview('提醒设置已更改，请重新预览日历。')
  })
  const refresh = async (course = '') => {
    await loadPersonalCalendar()
    if (!course) return
    const matchingCard = [...root.querySelectorAll<HTMLElement>('[data-ct-course-name]')]
      .find((card) => card.dataset.ctCourseName === course)
    if (!matchingCard) return
    matchingCard.classList.add('ct-source-course-focused')
    matchingCard.focus({ preventScroll: true })
    matchingCard.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    window.setTimeout(() => matchingCard.classList.remove('ct-source-course-focused'), 2400)
  }
  return { refresh }
}
