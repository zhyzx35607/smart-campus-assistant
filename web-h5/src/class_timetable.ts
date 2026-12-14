import {
  expandSemester, exportSemesterCalendar, mapTimetableRows, parseCsv, parseWeeks, validateSemesterOptions,
} from './semester_calendar'
import type { CalendarMeeting, CalendarOccurrence, ColumnMapping, SemesterOptions } from './semester_calendar'
import {
  downloadCalendarExport, exportCourseCalendar, getCourseCalendar, isOffline, listCoursework, listExamItinerary,
  previewCalendarExport,
} from './api'
import type {
  CalendarCourseworkSnapshot, CalendarExportInput, CalendarExportPreview, CourseworkItem, CourseCalendar,
  CourseCalendarAdjustment, CourseCalendarCourse, ExamItineraryItem,
} from './api'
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
  currentCoursework: (studentId: string) => CalendarCourseworkSnapshot[] = () => [],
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
          <button id="ct-export" type="button" ${isOffline ? 'disabled' : ''}>导出日历 (.ics)</button>
        </div>
        <div id="ct-personal-export-status" role="status" aria-live="polite"></div>
        <details id="ct-combined-export" class="ct-combined-export">
          <summary>导出课程与作业日历 (.ics)</summary>
          <div class="ct-fields">
            <label>导出内容<select id="ct-export-kind">
              <option value="all">全部</option><option value="courses">仅课程</option><option value="coursework">仅作业</option>
            </select></label>
            <label>课表来源<select id="ct-export-source">
              <option value="server">当前学号课表</option><option value="local">此浏览器课表</option>
            </select></label>
            <label>开始日期<input id="ct-export-start" type="date"></label>
            <label>结束日期<input id="ct-export-end" type="date"></label>
          </div>
          <p class="ct-muted">日期范围含开始和结束当天；留空可导出全部日期。作业包含当前学号的校园服务记录与此浏览器事项。</p>
          <div class="ct-personal-actions">
            <button id="ct-preview" type="button" class="ct-secondary" ${isOffline ? 'disabled' : ''}>预览</button>
            <button id="ct-calendar-download" type="button" ${isOffline ? 'disabled' : ''}>下载日历 (.ics)</button>
          </div>
          <div id="ct-export-preview" aria-live="polite"></div>
          <div id="ct-combined-export-status" role="status" aria-live="polite">${isOffline ? '<p class="ct-notice">连接校园服务后可预览并导出课程与作业日历。</p>' : ''}</div>
        </details>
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
        <div id="ct-calendar" aria-live="polite"></div>
      </section>
    </div>`

  const find = <T extends HTMLElement = HTMLElement>(id: string) => root.querySelector<T>(`#${id}`)!
  const optionForm = find<HTMLFormElement>('ct-options')
  const classForm = find<HTMLFormElement>('ct-class-form')
  const currentStudent = () => document.querySelector<HTMLInputElement>('#student')?.value.trim() || 'demo-001'
  let personalCalendarRequest = 0
  let serverCalendar: CourseCalendar | null = null
  let serverCalendarStudent = ''
  let personalExams: ExamItineraryItem[] = []
  let personalExamsStudent = ''
  let personalCoursework: CourseworkItem[] = []
  let personalCourseworkStudent = ''
  let combinedExportRequest = 0
  let previewInput = ''
  const combinedExportStatus = (message: string, error = false) => {
    find('ct-combined-export-status').innerHTML = `<p class="ct-notice${error ? ' ct-error' : ''}">${clean(message)}</p>`
  }
  const setCombinedExportBusy = (busy: boolean) => {
    find<HTMLButtonElement>('ct-preview').disabled = isOffline || busy
    find<HTMLButtonElement>('ct-calendar-download').disabled = isOffline || busy
  }
  const invalidateCombinedExport = () => {
    combinedExportRequest += 1
    previewInput = ''
    find('ct-export-preview').replaceChildren()
    if (!isOffline) find('ct-combined-export-status').replaceChildren()
    setCombinedExportBusy(false)
  }
  const calendarExportInput = (studentId: string): CalendarExportInput => {
    const exportStart = find<HTMLInputElement>('ct-export-start').value
    const exportEnd = find<HTMLInputElement>('ct-export-end').value
    if (exportStart && exportEnd && exportStart > exportEnd) {
      throw new Error('开始日期不能晚于结束日期。')
    }
    const input: CalendarExportInput = {
      student_id: studentId,
      kind: find<HTMLSelectElement>('ct-export-kind').value as CalendarExportInput['kind'],
      reminder_minutes: Number(find<HTMLSelectElement>('ct-reminder').value),
      coursework: currentCoursework(studentId),
    }
    if (exportStart) input.export_start = exportStart
    if (exportEnd) input.export_end = exportEnd
    if (find<HTMLSelectElement>('ct-export-source').value === 'local') {
      input.timetable_snapshot = {
        options: { ...state.options },
        meetings: state.meetings.map((meeting) => ({ ...meeting, weeks: meeting.weeks ? [...meeting.weeks] : null })),
        exclusions: state.exclusions.map((exclusion) => ({ ...exclusion })),
      }
    }
    return input
  }
  const renderCalendarExportPreview = (preview: CalendarExportPreview) => {
    const counts = [
      ['total', '事件总数', preview.total],
      ['course', '课程', preview.course_count],
      ['coursework', '作业', preview.coursework_count],
      ['all-day', '全天事项', preview.all_day_count],
      ['skipped', '已跳过', preview.skipped_count],
    ] as const
    find('ct-export-preview').innerHTML = `
      <dl class="ct-export-counts">${counts.map(([name, label, count]) => `<div><dt>${label}</dt><dd data-calendar-count="${name}">${count}</dd></div>`).join('')}</dl>
      <p class="ct-muted">时区 <span id="ct-export-time-zone">${clean(preview.time_zone)}</span></p>
      ${preview.skipped.length ? `<ul id="ct-export-skipped">${preview.skipped.map((item) => `<li><strong>${clean(item.title)}</strong> · ${clean(item.reason)}</li>`).join('')}</ul>` : ''}`
  }
  const runCalendarExport = async (format: 'preview' | 'ics') => {
    const requestId = ++combinedExportRequest
    const studentId = currentStudent()
    const isCurrent = () => requestId === combinedExportRequest && studentId === currentStudent()
    try {
      const input = calendarExportInput(studentId)
      const signature = JSON.stringify(input)
      if (signature !== previewInput) find('ct-export-preview').replaceChildren()
      setCombinedExportBusy(true)
      combinedExportStatus(format === 'preview' ? '正在预览日历事件…' : '正在生成日历文件…')
      if (format === 'preview') {
        const preview = await previewCalendarExport(input)
        if (!isCurrent()) return
        renderCalendarExportPreview(preview)
        previewInput = signature
        combinedExportStatus('预览已更新。')
      } else {
        const calendar = await downloadCalendarExport(input)
        if (!isCurrent()) return
        const url = URL.createObjectURL(new Blob([calendar.content], { type: 'text/calendar;charset=utf-8' }))
        const link = document.createElement('a')
        link.href = url
        link.download = calendar.filename
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
        combinedExportStatus('日历文件已下载。')
      }
    } catch (error) {
      if (isCurrent()) combinedExportStatus(error instanceof Error ? error.message : '日历导出失败。', true)
    } finally {
      if (isCurrent()) setCombinedExportBusy(false)
    }
  }
  const personalStatus = (message: string, error = false) => {
    find('ct-personal-status').innerHTML = `<p class="ct-notice${error ? ' ct-error' : ''}">${clean(message)}</p>`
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
  const renderPersonalPreview = () => {
    const hasCalendar = Boolean(serverCalendar && serverCalendarStudent === currentStudent())
    const hasExams = personalExamsStudent === currentStudent()
    const hasCoursework = personalCourseworkStudent === currentStudent()
    if (hasCalendar || hasExams || hasCoursework) {
      renderPersonalCalendar(hasCalendar ? serverCalendar : null)
      find<HTMLButtonElement>('ct-export').disabled = !hasCalendar && !personalExams.length
    } else {
      find('ct-personal-content').setAttribute('hidden', '')
    }
  }
  const loadPersonalCalendar = async () => {
    const requestId = ++personalCalendarRequest
    const studentId = currentStudent()
    serverCalendar = null
    serverCalendarStudent = ''
    personalExams = []
    personalExamsStudent = ''
    personalCoursework = []
    personalCourseworkStudent = ''
    find<HTMLButtonElement>('ct-export').disabled = true
    renderPersonalPreview()
    if (isOffline) {
      personalStatus('正在读取此浏览器保存的考试和作业安排…')
      const [examsResult, courseworkResult] = await Promise.allSettled([
        listExamItinerary(studentId), listCoursework(studentId, '', browserZone),
      ])
      if (requestId !== personalCalendarRequest || studentId !== currentStudent()) return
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
    const [calendarResult, examsResult, courseworkResult] = await Promise.allSettled([
      getCourseCalendar(studentId), listExamItinerary(studentId), listCoursework(studentId, '', browserZone),
    ])
    if (requestId !== personalCalendarRequest || studentId !== currentStudent()) return
    if (calendarResult.status === 'fulfilled') {
      serverCalendar = calendarResult.value
      serverCalendarStudent = studentId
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
    const failures = [
      calendarResult.status === 'rejected' ? '个人课表读取失败。' : '',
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
  const escapeStatus = (message: string, error = false) => {
    const target = find('ct-import-status')
    target.innerHTML = `<p class="ct-notice${error ? ' ct-error' : ''}">${clean(message)}</p>`
  }
  const save = () => {
    try { localStorage.setItem(storageKey, JSON.stringify(state)) } catch { /* Keep this session usable if storage is full. */ }
    if (find<HTMLSelectElement>('ct-export-source').value === 'local') invalidateCombinedExport()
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
    state.week = Number((event.currentTarget as HTMLSelectElement).value)
    save()
    renderCalendar()
  })
  find('ct-preview').addEventListener('click', () => void runCalendarExport('preview'))
  find('ct-calendar-download').addEventListener('click', () => void runCalendarExport('ics'))
  find('ct-combined-export').addEventListener('input', invalidateCombinedExport)
  find('ct-combined-export').addEventListener('change', invalidateCombinedExport)
  find('ct-reminder').addEventListener('change', invalidateCombinedExport)
  find<HTMLButtonElement>('ct-export').addEventListener('click', async (event) => {
    const button = event.currentTarget as HTMLButtonElement
    const studentId = currentStudent()
    const requestId = personalCalendarRequest
    const isCurrent = () => requestId === personalCalendarRequest && studentId === currentStudent()
    const hasCalendar = Boolean(serverCalendar && serverCalendarStudent === studentId)
    const hasExams = personalExamsStudent === studentId
    if (!hasCalendar && !hasExams) {
      personalStatus('请先读取当前学号对应的课表与考试安排，再导出日历。', true)
      void loadPersonalCalendar()
      return
    }
    const status = find('ct-personal-export-status')
    const reminderMinutes = Number(find<HTMLSelectElement>('ct-reminder').value)
    const exams = hasExams ? [...personalExams] : []
    const timeZone = serverCalendar?.semester.time_zone ?? state.options.timeZone
    button.disabled = true
    status.innerHTML = '<p class="ct-notice">正在生成日历文件…</p>'
    try {
      const calendar = hasCalendar
        ? await exportCourseCalendar(studentId, reminderMinutes)
        : exportSemesterCalendar([], state.options)
      if (!isCurrent()) return
      const withExams = appendExamEvents(calendar, exams, timeZone)
      const url = URL.createObjectURL(new Blob([withExams], { type: 'text/calendar;charset=utf-8' }))
      const link = document.createElement('a')
      link.href = url
      link.download = '个人课表.ics'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      status.innerHTML = `<p class="ct-notice">${hasCalendar ? '个人课表和考试' : '个人考试'}日历文件已下载，提醒设置为${reminderMinutes ? `提前 ${reminderMinutes} 分钟` : '不提醒'}。</p>`
    } catch (error) {
      if (isCurrent()) status.innerHTML = `<p class="ct-notice ct-error">${clean(error instanceof Error ? error.message : '日历导出失败。')}</p>`
    } finally {
      if (isCurrent()) {
        button.disabled = serverCalendarStudent !== studentId
          && (personalExamsStudent !== studentId || !personalExams.length)
      }
    }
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
  const studentInput = document.querySelector<HTMLInputElement>('#student')
  const resetStudentCalendar = () => {
    serverCalendar = null
    serverCalendarStudent = ''
    personalExams = []
    personalExamsStudent = ''
    personalCoursework = []
    personalCourseworkStudent = ''
    personalCalendarRequest += 1
    invalidateCombinedExport()
    find<HTMLButtonElement>('ct-export').disabled = true
    find('ct-personal-export-status').replaceChildren()
    find('ct-personal-content').setAttribute('hidden', '')
    personalStatus('学号已更改，请读取对应课表。')
  }
  studentInput?.addEventListener('input', resetStudentCalendar)
  studentInput?.addEventListener('change', resetStudentCalendar)
  const refresh = async (course = '') => {
    invalidateCombinedExport()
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
