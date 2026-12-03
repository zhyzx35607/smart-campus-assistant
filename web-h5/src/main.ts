import { chat, isOffline, textbookRequest, tool } from './api'
import type { Textbook, TextbookReservationView } from './api'
import type { ChatReply, Fields, Row } from './demo'
import {
  dailyMinutes as assignmentDailyMinutes, exportAssignmentCalendar, newAssignmentId, parseAssignmentCsv,
  planAssignments, remainingMinutes, unscheduledWork, validDate,
} from './assignment_planner'
import type { Assignment, AssignmentBlock } from './assignment_planner'
import {
  exportCalendar, findStudySuggestions, mondayOf, newId, overlappingClasses, parseTimetableCsv,
  validTime,
} from './timetable_planner'
import type { ClassMeeting, PlannerData, StudySuggestion } from './timetable_planner'
import {
  expandSemester, exportSemesterCalendar, mapTimetableRows, parseCsv, validateSemesterOptions,
} from './semester_calendar'
import type {
  CalendarMeeting, CalendarOccurrence, ColumnMapping, SemesterOptions,
} from './semester_calendar'
import './style.css'

const tabs = [
  ['chat', '问答', '✦'],
  ['schedule', '课表', '▤'],
  ['planner', '自习计划', '◷'],
  ['assignments', '作业计划', '✓'],
  ['class-calendar', '日历导入', '▣'],
  ['classrooms', '空教室', '▦'],
  ['booking', '研讨间', '◷'],
  ['lost', '失物广场', '⌕'],
  ['textbooks', '二手教材', '📚'],
]

const text = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const localDate = new Date()
localDate.setMinutes(localDate.getMinutes() - localDate.getTimezoneOffset())
const today = localDate.toISOString().slice(0, 10)
const plannerStorageKey = 'nebula-study-planner-v1'
const assignmentStorageKey = 'nebula-assignment-planner-v1'

interface AssignmentPlannerData {
  assignments: Assignment[]
  blocks: AssignmentBlock[]
  dailyMinutes: number
}

function loadAssignmentPlanner(): AssignmentPlannerData {
  try {
    const saved = localStorage.getItem(assignmentStorageKey)
    if (saved) {
      const data = JSON.parse(saved) as AssignmentPlannerData
      if (Array.isArray(data.assignments) && Array.isArray(data.blocks)) {
        return { assignments: data.assignments, blocks: data.blocks, dailyMinutes: Number(data.dailyMinutes) || 90 }
      }
    }
  } catch {
    // Start fresh when browser storage is empty or invalid.
  }
  return { assignments: [], blocks: [], dailyMinutes: 90 }
}

const assignmentPlanner = loadAssignmentPlanner()
const saveAssignmentPlanner = () => {
  try {
    localStorage.setItem(assignmentStorageKey, JSON.stringify(assignmentPlanner))
  } catch {
    // Keep edits in memory if browser storage is unavailable.
  }
}

function loadPlanner(): PlannerData {
  try {
    const saved = localStorage.getItem(plannerStorageKey)
    if (saved) {
      const data = JSON.parse(saved) as PlannerData
      if (Array.isArray(data.classes) && Array.isArray(data.sessions)) return data
    }
  } catch {
    // A fresh planner is available if browser storage is empty or invalid.
  }
  return { classes: [], sessions: [] }
}

const planner = loadPlanner()
const savePlanner = () => {
  try {
    localStorage.setItem(plannerStorageKey, JSON.stringify(planner))
  } catch {
    // Keep changes in memory when browser storage is unavailable.
  }
}

const dayOptions = ['一', '二', '三', '四', '五', '六', '日']
  .map((day, index) => `<option value="${index + 1}">星期${day}</option>`).join('')

const timeFields = `<label>日期<input type="date" name="date" value="${today}" required></label>
  <label>开始时间<input type="time" name="start" value="09:00" required></label>
  <label>结束时间<input type="time" name="end" value="10:00" required></label>`

const app = document.querySelector<HTMLDivElement>('#app')!
app.innerHTML = `
  <header class="site-header"><div class="header-inner">
    <div class="identity"><span class="mark" aria-hidden="true">✦</span><div><strong>星云大学</strong><span>Nebula University</span></div></div>
    <span class="mode"><i></i>${isOffline ? '离线演示' : '后端已配置'}</span>
  </div></header>
  <main>
    <section class="hero"><div><h1>校园助手</h1><p>查规章、看课表、找教室，办理日常校务。</p></div>
      <label>学号<input id="student" value="demo-001" maxlength="64" aria-describedby="student-note"><small id="student-note">演示账号 demo-001 / demo-002，可切换买家和卖家</small></label>
    </section>
    <nav aria-label="校园服务">${tabs.map(([id, name, symbol]) =>
      `<button type="button" data-tab="${id}" aria-controls="${id}"><span aria-hidden="true">${symbol}</span>${name}</button>`,
    ).join('')}</nav>
    <section class="panel" id="chat">
      <h2>校园问答</h2>
      <div class="prompts" aria-label="示例问题">
        <button type="button" data-prompt="图书馆可以借几本书？">图书借阅</button>
        <button type="button" data-prompt="补选和退选有什么规定？">选课规定</button>
        <button type="button" data-prompt="星期一的课表是什么？">星期一课表</button>
      </div>
      <div id="conversation" role="log" aria-live="polite"></div>
      <form id="ask" class="chat-form">
        <label class="visually-hidden" for="message">校园问题</label>
        <input id="message" name="message" autocomplete="off" required maxlength="1000" placeholder="例如：如何办理缓考？">
        <button>发送</button>
      </form>
      <div id="ask-status" role="status"></div>
    </section>
    <section class="panel" id="schedule" hidden>
      <h2>课表与考试安排</h2>
      <form id="schedule-form" class="fields">
        <label>星期<select name="weekday"><option value="">全部</option>${dayOptions}</select></label>
        <label>类型<select name="kind"><option value="">全部</option><option value="course">课程</option><option value="exam">考试</option></select></label>
        <button>查询安排</button>
      </form>
      <div id="schedule-results" role="status"></div>
    </section>
    <section class="panel" id="planner" hidden>
      <h2>每周自习计划</h2>
      <p class="planner-intro">导入或手动整理每周课程，在空档中安排自习。课表保存在此浏览器中。</p>
      <form id="planner-import" class="planner-import">
        <label>课程 CSV 文件<input type="file" name="timetable" accept=".csv,text/csv" required></label>
        <button>导入课表</button>
      </form>
      <div id="planner-status" role="status"></div>
      <div id="overlap-warning" role="status"></div>
      <div class="planner-toolbar">
        <label>显示这一周<input id="week-start" type="date" required></label>
        <button type="button" class="secondary" id="export-calendar">导出本周日历 (.ics)</button>
      </div>
      <div id="week-calendar" class="week-calendar" aria-label="每周课程和自习日历"></div>
      <h3>查找自习时间</h3>
      <form id="study-search" class="fields study-search">
        <label>时长（分钟）<input type="number" name="duration" min="15" max="600" step="15" value="90" required></label>
        <label>每天最早开始<input type="time" name="windowStart" value="09:00" required></label>
        <label>每天最晚结束<input type="time" name="windowEnd" value="18:00" required></label>
        <button>查找自习时间</button>
      </form>
      <div id="study-suggestions" role="status"></div>
      <div class="subheading planner-heading"><h3>每周课程（可直接修改）</h3><button type="button" class="secondary" id="add-class">添加课程</button></div>
      <div class="class-table-wrap">
        <table class="class-table">
          <thead><tr><th>星期</th><th>开始</th><th>结束</th><th>课程</th><th>教室</th><th><span class="visually-hidden">操作</span></th></tr></thead>
          <tbody id="class-list"></tbody>
        </table>
      </div>
    </section>
    <section class="panel" id="assignments" hidden>
      <h2>作业与每日学习计划</h2>
      <p class="planner-intro">按截止日期安排剩余工作。计划保存在此浏览器中；已完成的工作不会再次安排。</p>
      <form id="assignment-form" class="fields assignment-entry">
        <label>作业名称<input name="title" maxlength="120" required placeholder="例如：实验报告"></label>
        <label>截止日期<input name="deadline" type="date" min="${today}" required value="${today}"></label>
        <label>预计总时长（分钟）<input name="estimated_minutes" type="number" min="1" step="1" required placeholder="180"></label>
        <button>添加作业</button>
      </form>
      <form id="assignment-import" class="planner-import">
        <label>作业 CSV 文件<input type="file" name="assignments" accept=".csv,text/csv" required></label>
        <button class="secondary">导入作业</button>
      </form>
      <div id="assignment-status" role="status" aria-live="polite"></div>
      <div class="assignment-toolbar">
        <label>每天可学习（分钟）<input id="assignment-daily-minutes" type="number" min="1" step="1" value="${assignmentPlanner.dailyMinutes}"></label>
        <div class="assignment-actions">
          <button type="button" id="replan-assignments">重新安排剩余工作</button>
          <button type="button" class="secondary" id="export-assignment-calendar">导出 iCalendar</button>
          <button type="button" class="secondary" id="print-assignment-checklist">打印清单</button>
        </div>
      </div>
      <h3>作业清单 · 按截止日期</h3>
      <div id="assignment-list" class="results"></div>
      <div id="assignment-unscheduled" role="status" aria-live="polite"></div>
      <h3>每日工作块</h3>
      <div id="assignment-blocks" class="assignment-blocks"></div>
    </section>
    <section class="panel" id="class-calendar" hidden>
      <h2>课表转手机日历</h2>
      <p class="calendar-intro">导入课程 CSV，设置学期与时区，检查每周或整学期安排后下载 .ics 文件。</p>
      <form id="calendar-upload" class="planner-import">
        <label>课程 CSV 文件<input id="calendar-file" type="file" accept=".csv,text/csv" required></label>
      </form>
      <div id="calendar-import-status" role="status"></div>
      <form id="calendar-setup-form" hidden>
        <h3>对应 CSV 列</h3>
        <div id="calendar-column-mapping" class="fields calendar-fields"></div>
        <h3>学期设置</h3>
        <div class="fields calendar-fields calendar-term-fields">
          <label>学期开始<input id="calendar-term-start" name="termStart" type="date" required></label>
          <label>学期结束<input id="calendar-term-end" name="termEnd" type="date" required></label>
          <label>教学周数<input id="calendar-week-count" name="teachingWeeks" type="number" min="1" max="52" value="16" required></label>
          <label>时区<select id="calendar-timezone" name="timeZone" required></select></label>
        </div>
        <button id="build-calendar-preview">生成学期预览</button>
      </form>
      <section id="calendar-preview-area" hidden aria-label="学期日历预览">
        <div id="calendar-boundaries" class="calendar-boundaries"></div>
        <div class="calendar-preview-toolbar">
          <div class="calendar-view-switch" aria-label="预览范围">
            <button type="button" id="calendar-view-week" class="secondary" aria-pressed="true">每周</button>
            <button type="button" id="calendar-view-semester" class="secondary" aria-pressed="false">整学期</button>
          </div>
          <label id="calendar-week-label">查看教学周<select id="calendar-week"></select></label>
          <button type="button" id="download-semester-calendar">下载整学期日历 (.ics)</button>
        </div>
        <div id="calendar-download-status" role="status"></div>
        <div id="calendar-preview" class="semester-preview" aria-live="polite"></div>
        <section class="skipped-dates">
          <h3>已跳过的日期</h3>
          <div id="calendar-skipped-dates" role="status"></div>
        </section>
      </section>
      <details class="calendar-reimport">
        <summary>更新或重新导入课表</summary>
        <ol>
          <li>选择修订后的 CSV 并重新对应列，生成的新预览会替换当前预览。</li>
          <li>下载新的 .ics 文件。</li>
          <li>在手机日历中删除上次导入的课程日历，再导入新文件，避免重复事件。</li>
        </ol>
      </details>
    </section>
    <section class="panel" id="classrooms" hidden>
      <h2>空闲教室</h2>
      <form id="classroom-form" class="fields">
        <label>教学楼<input name="building" placeholder="全部教学楼"></label>
        <label>最少座位数<input type="number" min="1" max="500" name="capacity" placeholder="不限"></label>
        ${timeFields}<button>查询教室</button>
      </form>
      <div id="classroom-results" role="status"></div>
    </section>
    <section class="panel" id="booking" hidden>
      <h2>图书馆研讨间</h2>
      <form id="booking-form" class="fields">
        <label>研讨间<select name="room_id" id="room-list" required><option value="">加载中</option></select></label>
        ${timeFields}<button>提交预约</button>
      </form>
      <div id="booking-action" role="status"></div>
      <div class="subheading"><h3>我的预约</h3><button type="button" class="secondary" id="refresh-booking">刷新</button></div>
      <div id="booking-results" role="status"></div>
    </section>
    <section class="panel" id="lost" hidden>
      <h2>失物广场</h2>
      <form id="lost-search" class="fields">
        <label>关键词<input name="query" placeholder="搜索物品或地点"></label>
        <label>状态<select name="status">
          <option value="">全部</option><option value="open">待认领</option><option value="claimed">待核销</option><option value="resolved">已核销</option>
        </select></label>
        <button>搜索失物</button>
      </form>
      <details><summary>发布失物或招领信息</summary>
        <form id="lost-post" class="fields">
          <label>类别<select name="kind"><option value="lost">寻物</option><option value="found">招领</option></select></label>
          <label>物品名称<input name="title" maxlength="80" required></label>
          <label>地点<input name="location" maxlength="100" required></label>
          <label class="wide">物品描述<textarea name="description" rows="3" maxlength="500" required></textarea></label>
          <button>发布</button>
        </form>
      </details>
      <div id="lost-action" role="status"></div>
      <div id="lost-results" role="status"></div>
    </section>
    <section class="panel" id="textbooks" hidden>
      <div class="subheading textbook-heading"><div><h2>校园二手教材</h2><p>按课程或书名查找，预约后在校内约定地点当面交接。</p></div>
        <div class="textbook-views" aria-label="教材视图">
          <button type="button" class="secondary" data-book-view="search" aria-pressed="true">找教材</button>
          <button type="button" class="secondary" data-book-view="mine" aria-pressed="false">我的发布</button>
          <button type="button" class="secondary" data-book-view="reservations" aria-pressed="false">我的预约</button>
        </div>
      </div>
      <div id="textbook-search-view">
        <form id="textbook-search" class="fields textbook-search">
          <label>书名或课程代码<input name="query" placeholder="例如：数据结构 / CS201"></label>
          <label>状态<select name="status"><option value="">全部状态</option><option value="available">可预约</option><option value="reserved">已预约</option><option value="sold">已售出</option></select></label>
          <button>搜索教材</button>
        </form>
        <div id="textbook-search-status" role="status"></div>
        <div id="textbook-results" class="textbook-grid" role="list"></div>
      </div>
      <div id="textbook-mine-view" hidden>
        <div class="subheading"><h3>我的发布</h3><button type="button" class="secondary" id="refresh-my-textbooks">刷新</button></div>
        <div id="my-textbook-results" class="textbook-grid" role="list"></div>
      </div>
      <div id="textbook-reservations-view" hidden>
        <div class="subheading"><h3>我的预约</h3><button type="button" class="secondary" id="refresh-textbook-reservations">刷新</button></div>
        <div id="my-textbook-reservations" class="textbook-grid" role="list"></div>
      </div>
      <details class="textbook-create">
        <summary>发布一本教材</summary>
        <form id="textbook-create" class="fields">
          <label>书名<input name="title" maxlength="100" required></label>
          <label>课程代码<input name="course_code" maxlength="32" placeholder="例如 CS201" required></label>
          <label>ISBN（可选）<input name="isbn" maxlength="20"></label>
          <label>成色<select name="condition" required><option value="">请选择</option><option value="new">近全新</option><option value="good">良好</option><option value="fair">有使用痕迹</option></select></label>
          <label>价格（元）<input name="price" type="number" min="0" step="0.01" required></label>
          <label>校内交接地点<input name="pickup_area" maxlength="100" placeholder="例如图书馆东门" required></label>
          <label class="wide">封面图片链接（可选）<input name="cover_image" type="url" placeholder="https://..."></label>
          <button>发布教材</button>
        </form>
        <div id="textbook-create-status" role="status"></div>
      </details>
      <section id="textbook-detail" class="textbook-detail" aria-live="polite" hidden></section>
    </section>
  </main>
  <footer>星云大学 · Nebula University</footer>
`

const find = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T
const student = () => find<HTMLInputElement>('student').value.trim() || 'demo-001'
const values = (form: HTMLFormElement): Fields => Object.fromEntries(
  Array.from(new FormData(form), ([name, value]) => {
    const input = String(value).trim()
    return [name, !input ? undefined : ['weekday', 'capacity'].includes(name) ? Number(input) : input]
  }),
)

function status(id: string, message: string, error = false) {
  find(id).replaceChildren()
  const paragraph = document.createElement('p')
  paragraph.className = error ? 'notice error' : 'notice'
  paragraph.textContent = message
  find(id).append(paragraph)
}

function form(id: string, output: string, submit: (form: HTMLFormElement) => Promise<void>) {
  const element = find<HTMLFormElement>(id)
  element.addEventListener('submit', async (event) => {
    event.preventDefault()
    const button = element.querySelector<HTMLButtonElement>('button')!
    if (button.disabled) return
    button.disabled = true
    find(output).replaceChildren()
    try {
      await submit(element)
    } catch (error) {
      status(output, error instanceof Error ? error.message : '请稍后重试。', true)
    } finally {
      button.disabled = false
    }
  })
}

const stateLabels: Record<string, string> = { booked: '已预约', confirmed: '已预约', active: '已预约', cancelled: '已取消', open: '待认领', claimed: '待核销', resolved: '已核销' }
const booked = (row: Row) => ['booked', 'confirmed', 'active'].includes(String(row.status))
const rowId = (row: Row) => row.id ?? row.item_id ?? row.booking_id

function action(label: string, name: string, row: Row) {
  return `<button type="button" class="secondary" data-act="${name}" data-id="${text(rowId(row))}" data-version="${text(row.version)}">${label}</button>`
}

function rowCard(name: string, row: Row, actions = false) {
  let title: unknown
  let detail: unknown[]
  let buttons = ''
  if (name === 'query_course_schedule') {
    title = row.title ?? row.course ?? row.course_name ?? row.name
    const kind = row.kind === 'exam' ? '考试' : '课程'
    const weekday = dayOptionsText[Number(row.weekday) - 1] ?? row.weekday
    detail = [kind, weekday, row.date, row.start, row.end, row.location ?? row.classroom]
  } else if (name === 'find_empty_classrooms') {
    title = row.name ?? row.room ?? row.room_id ?? row.id
    detail = [row.building, row.capacity !== undefined ? `${row.capacity} 座` : undefined, row.start, row.end]
  } else if (name === 'book_study_room') {
    title = row.room_name ?? row.room_id
    detail = [row.date, row.start, row.end, stateLabels[String(row.status)] ?? row.status]
    if (actions && booked(row)) buttons = action('取消预约', 'cancel', row)
  } else {
    title = row.title
    detail = [row.kind === 'found' ? '招领' : '寻物', row.location, stateLabels[String(row.status)] ?? row.status, row.description]
    const author = row.student_id ?? row.poster_id ?? row.owner_id
    if (actions && row.status === 'open' && row.kind === 'found' && author !== student()) buttons = action('认领', 'claim', row)
    if (actions && row.status === 'claimed' && author === student()) buttons = action('核销', 'resolve', row)
  }
  return `<article class="result"><strong>${text(title)}</strong><p>${detail.filter(Boolean).map(text).join(' · ')}</p>${buttons}</article>`
}

const dayOptionsText = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']

let plannerSuggestions: StudySuggestion[] = []
let hasSearchedForStudyTime = false

function dateInWeek(weekStart: string, offset: number): string {
  const [year, month, day] = weekStart.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + offset)).toISOString().slice(0, 10)
}

function renderClassEditor() {
  const body = find('class-list')
  body.innerHTML = planner.classes.length ? planner.classes.map((meeting) => `<tr data-class="${text(meeting.id)}">
    <td><select data-field="weekday" aria-label="课程星期">${dayOptionsText.map((label, index) => `<option value="${index + 1}" ${meeting.weekday === index + 1 ? 'selected' : ''}>${label}</option>`).join('')}</select></td>
    <td><input data-field="start" type="time" value="${text(meeting.start)}" aria-label="课程开始时间"></td>
    <td><input data-field="end" type="time" value="${text(meeting.end)}" aria-label="课程结束时间"></td>
    <td><input data-field="course" value="${text(meeting.course)}" aria-label="课程名称" maxlength="100"></td>
    <td><input data-field="room" value="${text(meeting.room)}" aria-label="教室" maxlength="100"></td>
    <td><button type="button" class="secondary remove-class" data-remove-class="${text(meeting.id)}">删除</button></td>
  </tr>`).join('') : '<tr><td colspan="6" class="empty-classes">还没有课程。选择 CSV 文件导入，或添加课程。</td></tr>'
}

function renderWeekCalendar() {
  const weekStart = find<HTMLInputElement>('week-start').value
  if (!weekStart) return
  find('week-calendar').innerHTML = dayOptionsText.map((label, index) => {
    const weekday = index + 1
    const date = dateInWeek(weekStart, index)
    const meetings = planner.classes.filter((meeting) => meeting.weekday === weekday)
      .map((meeting) => ({ start: meeting.start, end: meeting.end, title: meeting.course, detail: meeting.room, kind: 'class' }))
    const sessions = planner.sessions.filter((session) => session.date === date)
      .map((session) => ({ start: session.start, end: session.end, title: session.title, detail: '', kind: 'study' }))
    const events = [...meetings, ...sessions].sort((a, b) => a.start.localeCompare(b.start))
    const content = events.length ? events.map((event) => `<article class="week-event ${event.kind}">
      <time>${text(event.start)}–${text(event.end)}</time><strong>${text(event.title)}</strong>${event.detail ? `<small>${text(event.detail)}</small>` : ''}
    </article>`).join('') : '<p class="empty-day">暂无安排</p>'
    return `<section class="week-day"><h4>${label}<small>${date.slice(5)}</small></h4>${content}</section>`
  }).join('')
}

function refreshPlanner() {
  renderClassEditor()
  renderWeekCalendar()
  if (hasSearchedForStudyTime) renderStudySuggestions()
  const conflicts = overlappingClasses(planner.classes)
  if (conflicts.length) {
    status('overlap-warning', `有 ${conflicts.length} 组课程时间重叠。请在下方修改课程后再查找空档。`, true)
  } else {
    find('overlap-warning').replaceChildren()
  }
}

function renderStudySuggestions() {
  hasSearchedForStudyTime = true
  const formElement = find<HTMLFormElement>('study-search')
  const valuesByName = Object.fromEntries(new FormData(formElement))
  const duration = Number(valuesByName.duration)
  const weekStart = find<HTMLInputElement>('week-start').value
  plannerSuggestions = findStudySuggestions(
    planner.classes, planner.sessions, weekStart, duration,
    String(valuesByName.windowStart), String(valuesByName.windowEnd),
  )
  find('study-suggestions').innerHTML = plannerSuggestions.length ? `<div class="results">${plannerSuggestions.map((suggestion, index) => `<article class="result suggestion">
    <strong>${dayOptionsText[suggestion.weekday - 1]} · ${suggestion.date}</strong>
    <p>${suggestion.start}–${suggestion.end} · ${duration} 分钟</p>
    <button type="button" data-add-suggestion="${index}">添加到日历</button>
  </article>`).join('')}</div>` : '<p class="notice">所选时段内没有符合时长的空档。可尝试延长可安排时段或缩短自习时长。</p>'
}

find<HTMLInputElement>('week-start').value = mondayOf(today)
refreshPlanner()

form('planner-import', 'planner-status', async (element) => {
  const file = (new FormData(element).get('timetable'))
  if (!(file instanceof File) || !file.size) throw Error('请选择 CSV 文件。')
  planner.classes = parseTimetableCsv(await file.text())
  savePlanner()
  refreshPlanner()
  const conflicts = overlappingClasses(planner.classes)
  status('planner-status', `已导入 ${planner.classes.length} 节每周课程。${conflicts.length ? '请检查下方标出的时间冲突。' : ''}`)
  element.reset()
})

form('study-search', 'study-suggestions', async () => renderStudySuggestions())

find('week-start').addEventListener('change', () => {
  const weekInput = find<HTMLInputElement>('week-start')
  weekInput.value = weekInput.value ? mondayOf(weekInput.value) : mondayOf(today)
  refreshPlanner()
})

find('class-list').addEventListener('change', (event) => {
  const input = (event.target as HTMLElement).closest<HTMLInputElement | HTMLSelectElement>('[data-field]')
  const row = input?.closest<HTMLTableRowElement>('[data-class]')
  if (!input || !row) return
  const meeting = planner.classes.find((item) => item.id === row.dataset.class)
  if (!meeting) return
  const field = input.dataset.field as keyof ClassMeeting
  const nextStart = field === 'start' ? input.value : meeting.start
  const nextEnd = field === 'end' ? input.value : meeting.end
  if ((field === 'course' && !input.value.trim()) || (field === 'start' || field === 'end') && (!validTime(input.value) || nextStart >= nextEnd)) {
    status('planner-status', field === 'course' ? '课程名称不能为空。' : '课程时间无效，且结束时间必须晚于开始时间。', true)
    refreshPlanner()
    return
  }
  if (field === 'weekday') meeting.weekday = Number(input.value)
  else if (field !== 'id') meeting[field] = input.value.trim()
  savePlanner()
  refreshPlanner()
  find('planner-status').replaceChildren()
})

find('class-list').addEventListener('click', (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-remove-class]')
  if (!button) return
  planner.classes = planner.classes.filter((meeting) => meeting.id !== button.dataset.removeClass)
  savePlanner()
  refreshPlanner()
})

find('add-class').addEventListener('click', () => {
  planner.classes.push({ id: newId('class'), weekday: 1, start: '08:00', end: '09:00', room: '', course: '新课程' })
  savePlanner()
  refreshPlanner()
})

find('study-suggestions').addEventListener('click', (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-add-suggestion]')
  if (!button) return
  const suggestion = plannerSuggestions[Number(button.dataset.addSuggestion)]
  if (!suggestion) return
  planner.sessions.push({ id: newId('study'), date: suggestion.date, start: suggestion.start, end: suggestion.end, title: '自习' })
  savePlanner()
  refreshPlanner()
  renderStudySuggestions()
  status('planner-status', `已添加 ${suggestion.date} ${suggestion.start}–${suggestion.end} 自习。`)
})

find('export-calendar').addEventListener('click', () => {
  const weekStart = find<HTMLInputElement>('week-start').value
  const calendar = exportCalendar(planner, weekStart, Intl.DateTimeFormat().resolvedOptions().timeZone)
  if (!planner.classes.length && !planner.sessions.some((session) => session.date >= weekStart && session.date <= dateInWeek(weekStart, 6))) {
    status('planner-status', '本周没有可导出的课程或自习。', true)
    return
  }
  const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `study-plan-${weekStart}.ics`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  status('planner-status', `已导出 ${weekStart} 这一周的课程和自习日历。`)
})

function renderAssignmentPlanner() {
  assignmentPlanner.assignments.sort((a, b) => a.deadline.localeCompare(b.deadline) || a.title.localeCompare(b.title))
  const byId = new Map(assignmentPlanner.assignments.map((assignment) => [assignment.id, assignment]))
  const assignmentList = find('assignment-list')
  assignmentList.innerHTML = assignmentPlanner.assignments.length ? assignmentPlanner.assignments.map((assignment) => {
    const remaining = remainingMinutes(assignment, assignmentPlanner.blocks)
    const completed = assignment.completedMinutes + assignmentPlanner.blocks
      .filter((block) => block.assignmentId === assignment.id && block.completed)
      .reduce((total, block) => total + block.minutes, 0)
    return `<article class="result assignment-row" data-assignment="${text(assignment.id)}">
      <div><strong>${text(assignment.title)}</strong><p>截止 ${text(assignment.deadline)} · 已完成 ${completed} / ${text(assignment.estimatedMinutes)} 分钟 · 剩余 ${remaining} 分钟</p></div>
      <label>预计总时长（分钟）<input type="number" min="1" step="1" value="${text(assignment.estimatedMinutes)}" data-assignment-field="estimate" aria-label="${text(assignment.title)}预计总时长"></label>
    </article>`
  }).join('') : '<p class="notice">还没有作业。可手动添加或导入 CSV。</p>'

  const pending = unscheduledWork(assignmentPlanner.assignments, assignmentPlanner.blocks)
  const pendingLabels = pending.map(({ assignmentId, minutes }) => {
    const assignment = byId.get(assignmentId)
    return assignment ? `<li><strong>${text(assignment.title)}</strong>：${minutes} 分钟</li>` : ''
  }).join('')
  const lateMinutes = assignmentPlanner.blocks.filter((block) => !block.completed && Boolean(byId.get(block.assignmentId)?.deadline && byId.get(block.assignmentId)!.deadline < block.date))
    .reduce((total, block) => total + block.minutes, 0)
  const allocatedBeyondEstimate = assignmentPlanner.assignments.map((assignment) => {
    const allocated = assignmentPlanner.blocks.filter((block) => block.assignmentId === assignment.id && !block.completed)
      .reduce((total, block) => total + block.minutes, 0)
    return Math.max(0, allocated - remainingMinutes(assignment, assignmentPlanner.blocks))
  }).reduce((total, minutes) => total + minutes, 0)
  const warningParts = []
  if (pending.length) warningParts.push(`<p class="notice warning">尚有工作未安排，截止日前每日预算不足或尚未重新规划：</p><ul>${pendingLabels}</ul>`)
  else warningParts.push('<p class="notice">剩余工作已安排或完成。</p>')
  if (lateMinutes) warningParts.push(`<p class="notice warning">有 ${lateMinutes} 分钟的工作块安排在截止日期之后。</p>`)
  if (allocatedBeyondEstimate) warningParts.push(`<p class="notice warning">当前工作块比剩余估计多 ${allocatedBeyondEstimate} 分钟；重新规划会按剩余估计重排。</p>`)
  find('assignment-unscheduled').innerHTML = warningParts.join('')

  const totals = assignmentDailyMinutes(assignmentPlanner.blocks, true)
  const grouped = new Map<string, AssignmentBlock[]>()
  for (const block of [...assignmentPlanner.blocks].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id))) {
    const group = grouped.get(block.date) ?? []
    group.push(block)
    grouped.set(block.date, group)
  }
  find('assignment-blocks').innerHTML = grouped.size ? [...grouped.entries()].map(([date, blocks]) => {
    const total = totals.get(date) ?? 0
    const overBudget = total > assignmentPlanner.dailyMinutes
    return `<section class="assignment-day ${overBudget ? 'over-budget' : ''}" data-day="${text(date)}">
      <h4>${text(date)} <span>${total} / ${text(assignmentPlanner.dailyMinutes)} 分钟${overBudget ? ' · 超出每日预算' : ''}</span></h4>
      ${blocks.map((block) => {
        const assignment = byId.get(block.assignmentId)
        if (!assignment) return ''
        const late = block.date > assignment.deadline
        return `<article class="assignment-block ${block.completed ? 'completed' : ''} ${late ? 'late' : ''}" data-block="${text(block.id)}" data-assignment-id="${text(block.assignmentId)}">
          <div class="assignment-block-title"><span class="checklist-mark" aria-hidden="true">${block.completed ? '☑' : '☐'}</span><strong>${text(assignment.title)}</strong>${late ? '<span class="late-label">晚于截止日期</span>' : ''}${block.completed ? '<span class="done-label">已完成</span>' : ''}</div>
          <label>日期<input type="date" min="${today}" value="${text(block.date)}" data-block-field="date" aria-label="${text(assignment.title)}工作日期" ${block.completed ? 'disabled' : ''}></label>
          <label>时长（分钟）<input type="number" min="1" step="1" value="${text(block.minutes)}" data-block-field="minutes" aria-label="${text(assignment.title)}工作时长" ${block.completed ? 'disabled' : ''}></label>
          <button type="button" class="secondary" data-complete-block="${text(block.id)}">${block.completed ? '恢复为未完成' : '标记完成'}</button>
        </article>`
      }).join('')}
    </section>`
  }).join('') : '<p class="notice">尚未生成每日工作块。添加作业后选择每日预算并重新规划。</p>'
}

find<HTMLInputElement>('assignment-daily-minutes').value = String(assignmentPlanner.dailyMinutes)
renderAssignmentPlanner()

form('assignment-form', 'assignment-status', async (element) => {
  const fields = values(element)
  const title = String(fields.title ?? '').trim()
  const deadline = String(fields.deadline ?? '')
  const estimatedMinutes = Number(fields.estimated_minutes)
  if (!title || !validDate(deadline) || !Number.isInteger(estimatedMinutes) || estimatedMinutes < 1) {
    throw Error('请填写作业名称、有效截止日期和正整数分钟数。')
  }
  assignmentPlanner.assignments.push({ id: newAssignmentId(), title, deadline, estimatedMinutes, completedMinutes: 0 })
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', '已添加作业。重新规划后会生成每日工作块。')
  element.reset()
  document.querySelector<HTMLInputElement>('#assignment-form [name="deadline"]')!.value = today
})

form('assignment-import', 'assignment-status', async (element) => {
  const file = new FormData(element).get('assignments')
  if (!(file instanceof File) || !file.size) throw Error('请选择 CSV 文件。')
  assignmentPlanner.assignments = parseAssignmentCsv(await file.text())
  assignmentPlanner.blocks = []
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', `已导入 ${assignmentPlanner.assignments.length} 项作业。`)
  element.reset()
})

find('assignment-daily-minutes').addEventListener('change', (event) => {
  const input = event.currentTarget as HTMLInputElement
  const value = Number(input.value)
  if (!Number.isInteger(value) || value < 1) {
    status('assignment-status', '每日预算必须是正整数分钟数。', true)
    input.value = String(assignmentPlanner.dailyMinutes)
    return
  }
  assignmentPlanner.dailyMinutes = value
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  find('assignment-status').replaceChildren()
})

find('replan-assignments').addEventListener('click', () => {
  const dailyInput = find<HTMLInputElement>('assignment-daily-minutes')
  const budget = Number(dailyInput.value)
  if (!Number.isInteger(budget) || budget < 1) {
    status('assignment-status', '每日预算必须是正整数分钟数。', true)
    dailyInput.focus()
    return
  }
  assignmentPlanner.dailyMinutes = budget
  const result = planAssignments(assignmentPlanner.assignments, assignmentPlanner.blocks, budget, today)
  assignmentPlanner.blocks = result.blocks
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  const remaining = result.unscheduled.reduce((total, item) => total + item.minutes, 0)
  status('assignment-status', remaining ? `计划已更新；仍有 ${remaining} 分钟无法在截止日期前安排。` : '计划已更新；剩余工作均已安排。')
})

find('assignment-list').addEventListener('change', (event) => {
  const input = (event.target as HTMLElement).closest<HTMLInputElement>('[data-assignment-field="estimate"]')
  const row = input?.closest<HTMLElement>('[data-assignment]')
  const assignment = assignmentPlanner.assignments.find((item) => item.id === row?.dataset.assignment)
  const value = Number(input?.value)
  if (!input || !assignment) return
  if (!Number.isInteger(value) || value < 1) {
    status('assignment-status', '预计总时长必须是正整数分钟数。', true)
    renderAssignmentPlanner()
    return
  }
  assignment.estimatedMinutes = value
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', '已更新预计总时长。重新规划以调整尚未完成的工作块。')
})

find('assignment-blocks').addEventListener('change', (event) => {
  const input = (event.target as HTMLElement).closest<HTMLInputElement>('[data-block-field]')
  const row = input?.closest<HTMLElement>('[data-block]')
  const block = assignmentPlanner.blocks.find((item) => item.id === row?.dataset.block)
  if (!input || !block || block.completed) return
  if (input.dataset.blockField === 'date') {
    if (!validDate(input.value) || input.value < today) {
      status('assignment-status', '工作日期必须是今天或未来的有效日期。', true)
      renderAssignmentPlanner()
      return
    }
    block.date = input.value
  } else {
    const minutes = Number(input.value)
    const assignment = assignmentPlanner.assignments.find((item) => item.id === block.assignmentId)
    const otherBlocks = assignmentPlanner.blocks.filter((item) => item.assignmentId === block.assignmentId && !item.completed && item.id !== block.id)
      .reduce((total, item) => total + item.minutes, 0)
    const available = assignment ? Math.max(0, remainingMinutes(assignment, assignmentPlanner.blocks) - otherBlocks) : 0
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > available) {
      status('assignment-status', `工作块时长必须为正整数，且不超过该作业剩余估计（${available} 分钟）。`, true)
      renderAssignmentPlanner()
      return
    }
    block.minutes = minutes
  }
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', '已更新工作块；每日预算和截止日期提醒已刷新。')
})

find('assignment-blocks').addEventListener('click', (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-complete-block]')
  if (!button) return
  const block = assignmentPlanner.blocks.find((item) => item.id === button.dataset.completeBlock)
  if (!block) return
  block.completed = !block.completed
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', block.completed ? '工作块已完成，剩余估计已更新。' : '工作块已恢复为未完成。')
})

find('export-assignment-calendar').addEventListener('click', () => {
  const calendar = exportAssignmentCalendar(assignmentPlanner.blocks, assignmentPlanner.assignments)
  if (!assignmentPlanner.blocks.some((block) => !block.completed)) {
    status('assignment-status', '当前没有未完成的工作块可导出。', true)
    return
  }
  const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'assignment-study-plan.ics'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  status('assignment-status', '已导出未完成工作块的 iCalendar 文件。')
})

find('print-assignment-checklist').addEventListener('click', () => window.print())

type SemesterPlan = { meetings: CalendarMeeting[]; options: SemesterOptions; skippedDates: Set<string> }
let calendarRows: string[][] = []
let calendarPlan: SemesterPlan | null = null
let calendarView: 'week' | 'semester' = 'week'

const calendarFieldLabels: Record<keyof ColumnMapping, string> = {
  course: '课程名称', weekday: '星期', start: '开始时间', end: '结束时间', room: '教室', weeks: '教学周（可选）',
}
const calendarAliases: Record<keyof ColumnMapping, string[]> = {
  course: ['course', 'coursename', '课程', '课程名称'],
  weekday: ['weekday', 'day', '星期', '周几'],
  start: ['start', 'starttime', '开始时间'],
  end: ['end', 'endtime', '结束时间'],
  room: ['room', 'classroom', 'location', '教室', '地点'],
  weeks: ['weeks', 'week', 'teachingweeks', '教学周', '周次'],
}

const calendarStart = mondayOf(today)
find<HTMLInputElement>('calendar-term-start').value = calendarStart
find<HTMLInputElement>('calendar-term-end').value = dateInWeek(calendarStart, 111)
const browserTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone
const timeZones = [...new Set(['Asia/Shanghai', 'America/New_York', 'Europe/London', 'UTC', browserTimeZone])]
const timeZoneSelect = find<HTMLSelectElement>('calendar-timezone')
timeZoneSelect.innerHTML = timeZones.map((zone) => `<option value="${text(zone)}" ${zone === (timeZones.includes(browserTimeZone) ? browserTimeZone : 'Asia/Shanghai') ? 'selected' : ''}>${text(zone)}</option>`).join('')

function renderColumnMapping(headers: string[]) {
  const requiredColumns: (keyof ColumnMapping)[] = ['course', 'weekday', 'start', 'end', 'room', 'weeks']
  find('calendar-column-mapping').innerHTML = requiredColumns.map((key) => {
    const normalized = (header: string) => header.toLowerCase().replace(/[\s_-]/g, '')
    const match = headers.find((header) => calendarAliases[key].includes(normalized(header)))
    const options = headers.map((header) => `<option value="${text(header)}" ${header === match ? 'selected' : ''}>${text(header)}</option>`).join('')
    return `<label>${calendarFieldLabels[key]}<select id="map-${key}" name="${key}" ${key === 'weeks' ? '' : 'required'}>
      ${key === 'weeks' ? '<option value="">不使用此列</option>' : ''}${options}</select></label>`
  }).join('')
}

function calendarOccurrences(): CalendarOccurrence[] {
  if (!calendarPlan) return []
  return expandSemester(calendarPlan.meetings, calendarPlan.options)
    .filter((event) => !calendarPlan!.skippedDates.has(event.date))
}

function renderSkippedDates() {
  if (!calendarPlan) return
  const dates = [...calendarPlan.skippedDates].sort()
  find('calendar-skipped-dates').innerHTML = dates.length ? `<ul class="skipped-list">${dates.map((date) => `<li data-calendar-date="${text(date)}">
    <time>${text(date)}</time><span>该日期的课程已跳过</span><button type="button" class="secondary" data-calendar-restore="${text(date)}">恢复</button>
  </li>`).join('')}</ul>` : '<p class="notice">没有跳过的课程日期。</p>'
}

function renderCalendarPreview() {
  if (!calendarPlan) return
  const { meetings, options } = calendarPlan
  const occurrences = calendarOccurrences()
  const firstMonday = mondayOf(options.termStart)
  const weekNumber = Number(find<HTMLSelectElement>('calendar-week').value || 1)
  const shown = calendarView === 'week' ? occurrences.filter((event) => event.week === weekNumber) : occurrences
  const weekdayOptions = dayOptionsText.map((label, index) => `<option value="${index + 1}">${label}</option>`).join('')
  find('calendar-preview').innerHTML = shown.length ? shown.map((event) => {
    const meeting = meetings.find((item) => item.id === event.id)!
    const chosenDay = weekdayOptions.replace(`value="${event.weekday}"`, `value="${event.weekday}" selected`)
    return `<article class="calendar-occurrence" data-calendar-event="${text(event.id)}" data-calendar-date="${text(event.date)}">
      <div class="calendar-occurrence-date"><time>${text(event.date)}</time><span>第 ${event.week} 周 · ${dayOptionsText[event.weekday - 1]}</span>
        <button type="button" class="secondary" data-calendar-skip="${text(event.date)}">跳过此日</button></div>
      <label>课程<input data-calendar-edit="course" data-meeting-id="${text(event.id)}" value="${text(event.course)}" maxlength="100"></label>
      <label>星期<select data-calendar-edit="weekday" data-meeting-id="${text(event.id)}">${chosenDay}</select></label>
      <label>开始<input type="time" data-calendar-edit="start" data-meeting-id="${text(event.id)}" value="${text(event.start)}"></label>
      <label>结束<input type="time" data-calendar-edit="end" data-meeting-id="${text(event.id)}" value="${text(event.end)}"></label>
      <label>教室<input data-calendar-edit="room" data-meeting-id="${text(event.id)}" value="${text(event.room)}" maxlength="100"></label>
      <small>${meeting.weeks ? `教学周 ${meeting.weeks.join(', ')}` : '每个教学周'}</small>
    </article>`
  }).join('') : '<p class="notice">当前范围没有课程。更改学期、周次或教学周后可继续检查。</p>'
  find('calendar-boundaries').textContent = `学期边界 ${options.termStart} 至 ${options.termEnd} · 预览周次按 ${firstMonday} 所在周起算 · ${options.teachingWeeks} 个教学周 · ${options.timeZone}`
  find('calendar-week-label').hidden = calendarView !== 'week'
  find<HTMLButtonElement>('calendar-view-week').setAttribute('aria-pressed', String(calendarView === 'week'))
  find<HTMLButtonElement>('calendar-view-semester').setAttribute('aria-pressed', String(calendarView === 'semester'))
  renderSkippedDates()
}

find<HTMLInputElement>('calendar-file').addEventListener('change', async (event) => {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  try {
    calendarRows = parseCsv(await file.text())
    renderColumnMapping(calendarRows[0])
    find('calendar-setup-form').removeAttribute('hidden')
    status('calendar-import-status', `已读取 ${calendarRows.length - 1} 行课程，请确认列对应关系和学期设置。`)
  } catch (error) {
    calendarRows = []
    find('calendar-setup-form').setAttribute('hidden', '')
    status('calendar-import-status', error instanceof Error ? error.message : 'CSV 无法读取。', true)
  }
})

find<HTMLFormElement>('calendar-setup-form').addEventListener('submit', (event) => {
  event.preventDefault()
  const formElement = event.currentTarget as HTMLFormElement
  const button = find<HTMLButtonElement>('build-calendar-preview')
  button.disabled = true
  try {
    const mappingValues = new FormData(formElement)
    const mapping: ColumnMapping = {
      course: String(mappingValues.get('course') ?? ''), weekday: String(mappingValues.get('weekday') ?? ''),
      start: String(mappingValues.get('start') ?? ''), end: String(mappingValues.get('end') ?? ''),
      room: String(mappingValues.get('room') ?? ''), weeks: String(mappingValues.get('weeks') ?? ''),
    }
    const options: SemesterOptions = {
      termStart: String(mappingValues.get('termStart') ?? ''), termEnd: String(mappingValues.get('termEnd') ?? ''),
      teachingWeeks: Number(mappingValues.get('teachingWeeks')), timeZone: String(mappingValues.get('timeZone') ?? ''),
    }
    validateSemesterOptions(options)
    const meetings = mapTimetableRows(calendarRows, mapping)
    expandSemester(meetings, options)
    calendarPlan = { meetings, options, skippedDates: new Set() }
    calendarView = 'week'
    find<HTMLSelectElement>('calendar-week').innerHTML = Array.from({ length: options.teachingWeeks }, (_, index) => {
      const firstMonday = mondayOf(options.termStart)
      const monday = dateInWeek(firstMonday, index * 7)
      return `<option value="${index + 1}">第 ${index + 1} 周 · ${monday}</option>`
    }).join('')
    find('calendar-preview-area').removeAttribute('hidden')
    find('calendar-download-status').replaceChildren()
    renderCalendarPreview()
    status('calendar-import-status', `预览已更新，共 ${meetings.length} 门课程，当前日历可按周或整学期检查。`)
  } catch (error) {
    status('calendar-import-status', error instanceof Error ? error.message : '请检查 CSV 与学期设置。', true)
  } finally {
    button.disabled = false
  }
})

find<HTMLSelectElement>('calendar-week').addEventListener('change', renderCalendarPreview)
find('calendar-view-week').addEventListener('click', () => {
  calendarView = 'week'
  renderCalendarPreview()
})
find('calendar-view-semester').addEventListener('click', () => {
  calendarView = 'semester'
  renderCalendarPreview()
})

find('calendar-preview').addEventListener('change', (event) => {
  const input = (event.target as HTMLElement).closest<HTMLInputElement | HTMLSelectElement>('[data-calendar-edit]')
  if (!input || !calendarPlan) return
  const meeting = calendarPlan.meetings.find((item) => item.id === input.dataset.meetingId)
  if (!meeting) return
  const field = input.dataset.calendarEdit as 'course' | 'weekday' | 'start' | 'end' | 'room'
  const value = input.value.trim()
  const nextStart = field === 'start' ? value : meeting.start
  const nextEnd = field === 'end' ? value : meeting.end
  if ((field === 'course' && !value) || (field === 'start' || field === 'end') && (!validTime(value) || nextStart >= nextEnd)) {
    status('calendar-import-status', field === 'course' ? '课程名称不能为空。' : '课程时间无效，且结束时间必须晚于开始时间。', true)
    renderCalendarPreview()
    return
  }
  if (field === 'weekday') meeting.weekday = Number(value)
  else if (field === 'course' || field === 'room') meeting[field] = value
  else meeting[field] = value
  renderCalendarPreview()
  find('calendar-import-status').replaceChildren()
})

find('calendar-preview').addEventListener('click', (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-calendar-skip]')
  if (!button || !calendarPlan) return
  calendarPlan.skippedDates.add(button.dataset.calendarSkip!)
  renderCalendarPreview()
})

find('calendar-skipped-dates').addEventListener('click', (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-calendar-restore]')
  if (!button || !calendarPlan) return
  calendarPlan.skippedDates.delete(button.dataset.calendarRestore!)
  renderCalendarPreview()
})

find('download-semester-calendar').addEventListener('click', () => {
  if (!calendarPlan) return
  const occurrences = calendarOccurrences()
  if (!occurrences.length) {
    status('calendar-download-status', '当前没有可下载的课程日期。', true)
    return
  }
  const calendar = exportSemesterCalendar(occurrences, calendarPlan.options)
  const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `class-timetable-${calendarPlan.options.termStart}-${calendarPlan.options.termEnd}.ics`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  status('calendar-download-status', `已下载 ${occurrences.length} 个课程事件。手机中已有旧日历时，请先删除旧日历再导入此文件。`)
})

function cards(name: string, rows: Row[] = [], actions = false) {
  return rows.length ? `<div class="results">${rows.map((row) => rowCard(name, row, actions)).join('')}</div>` : '<p class="notice">暂无符合条件的记录。</p>'
}

function renderReply(question: string, reply: ChatReply) {
  const citations = reply.citations.map((citation) =>
    `<article class="citation"><strong>${text(citation.title)} · ${text(citation.article)}</strong><p>${text(citation.text)}</p></article>`,
  ).join('')
  const rows = reply.tool && reply.data?.items?.length ? cards(reply.tool, reply.data.items) : ''
  find('conversation').insertAdjacentHTML('beforeend',
    `<div class="exchange"><p class="question">${text(question)}</p><div class="answer"><p>${text(reply.answer)}</p>${citations}${rows}</div></div>`,
  )
}

form('ask', 'ask-status', async (element) => {
  const message = values(element).message
  if (typeof message !== 'string') throw Error('请输入问题。')
  renderReply(message, await chat(message, student()))
  element.reset()
  find<HTMLInputElement>('message').focus()
})

find('chat').addEventListener('click', (event) => {
  const target = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-prompt]')
  if (!target) return
  find<HTMLInputElement>('message').value = target.dataset.prompt!
  find<HTMLFormElement>('ask').requestSubmit()
})

form('schedule-form', 'schedule-results', async (element) => {
  const name = 'query_course_schedule'
  const result = await tool(name, { ...values(element), student_id: student() })
  find('schedule-results').innerHTML = cards(name, result.items)
})

form('classroom-form', 'classroom-results', async (element) => {
  const name = 'find_empty_classrooms'
  const result = await tool(name, values(element))
  find('classroom-results').innerHTML = cards(name, result.items)
})

async function bookings() {
  const name = 'book_study_room'
  try {
    const result = await tool(name, { action: 'list', student_id: student() })
    const list = find<HTMLSelectElement>('room-list')
    const previous = list.value
    list.replaceChildren()
    for (const room of result.rooms ?? []) {
      list.add(new Option(`${room.name ?? room.id} · ${room.capacity} 人`, String(room.id ?? room.room_id)))
    }
    if (!list.options.length) list.add(new Option('暂无研讨间', ''))
    if (Array.from(list.options).some((option) => option.value === previous)) list.value = previous
    find('booking-results').innerHTML = cards(name, result.items, true)
  } catch (error) {
    status('booking-results', error instanceof Error ? error.message : '预约加载失败。', true)
  }
}

form('booking-form', 'booking-action', async (element) => {
  await tool('book_study_room', { ...values(element), action: 'book', student_id: student() })
  status('booking-action', '已提交预约。')
  await bookings()
})

find('refresh-booking').addEventListener('click', bookings)

async function searchLost() {
  const name = 'search_lost_and_found'
  const result = await tool(name, values(find<HTMLFormElement>('lost-search')))
  find('lost-results').innerHTML = cards(name, result.items, true)
}

form('lost-search', 'lost-results', searchLost)
form('lost-post', 'lost-action', async (element) => {
  const result = await tool('post_lost_item', { ...values(element), action: 'post', student_id: student() })
  status('lost-action', '已发布失物信息。')
  const matches = result.items ?? result.matches
  if (matches?.length) {
    find('lost-action').insertAdjacentHTML('beforeend', '<h3>可能匹配的物品</h3>' + cards('search_lost_and_found', matches))
  }
  element.reset()
  await searchLost()
})

function handleAction(container: string, output: string, callback: (dataset: DOMStringMap) => Promise<void>) {
  find(container).addEventListener('click', async (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('button[data-act]')
    if (!button) return
    button.disabled = true
    try {
      await callback(button.dataset)
    } catch (error) {
      status(output, error instanceof Error ? error.message : '请稍后重试。', true)
    } finally {
      button.disabled = false
    }
  })
}

handleAction('booking-results', 'booking-action', async ({ act, id, version }) => {
  await tool('book_study_room', { action: act, booking_id: Number(id), version: Number(version), student_id: student() })
  status('booking-action', '已取消预约。')
  await bookings()
})

handleAction('lost-results', 'lost-action', async ({ act, id, version }) => {
  await tool('post_lost_item', { action: act, item_id: Number(id), version: Number(version), student_id: student() })
  status('lost-action', act === 'claim' ? '已提交认领。' : '已核销。')
  await searchLost()
})

const textbookStatusLabels: Record<string, string> = { available: '可预约', reserved: '等待当面交接', sold: '已完成交接' }
const reservationStatusLabels: Record<string, string> = { active: '等待交接', reserved: '等待交接', cancelled: '已取消', released: '已释放', completed: '已完成交接' }
const conditionLabels: Record<string, string> = { new: '近全新', like_new: '近全新', good: '良好', fair: '有使用痕迹' }
const demoNames: Record<string, string> = { 'demo-001': '演示学员甲', 'demo-002': '演示学员乙' }
let activeTextbookView = 'search'
let selectedTextbook: Textbook | null = null

function currentReservation(item: Textbook): TextbookReservationView | null {
  const reservation = item.active_reservation ?? item.reservation ?? item.handover ??
    (item.reservation_id ? {
      id: item.reservation_id, reservation_id: item.reservation_id, listing_id: item.id,
      seller_id: item.seller_id, buyer_id: item.buyer_id ?? '', status: item.reservation_status ?? 'active',
      reservation_status: item.reservation_status,
    } : null)
  if (!reservation) return null
  const state = reservation.status ?? reservation.reservation_status
  return {
    ...reservation,
    id: reservation.id ?? reservation.reservation_id,
    listing_id: reservation.listing_id ?? item.id,
    seller_id: reservation.seller_id ?? item.seller_id,
    buyer_id: reservation.buyer_id ?? item.buyer_id ?? '',
    status: state === 'active' ? 'reserved' : state,
    reservation_status: state,
  }
}

function textbookSummary(item: Textbook) {
  const reservation = currentReservation(item)
  const buyer = reservation?.buyer_id || item.buyer_id
  if (item.status !== 'reserved' && item.status !== 'sold') return ''
  return `<div class="handover"><strong>${item.status === 'sold' ? '交接记录' : '当面交接摘要'}</strong>
    <p>卖家：${text(demoNames[item.seller_id] ?? item.seller_id)} · 买家：${text(demoNames[buyer ?? ''] ?? buyer ?? '待确认')}</p>
    <p>地点：${text(item.pickup_area)} · 价格：¥${text(item.price)}</p>
    <p>教材：${text(item.title)}（${text(item.course_code)}）</p>${item.handover_summary || reservation?.handover_summary ? `<p>${text(item.handover_summary ?? reservation?.handover_summary)}</p>` : ''}</div>`
}

function safeImage(url?: string | null) {
  if (!url) return ''
  try {
    const parsed = new URL(url, window.location.href)
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : ''
  } catch {
    return ''
  }
}

function textbookCard(item: Textbook, mode: 'search' | 'mine' | 'reservation') {
  const cover = safeImage(item.cover_image)
  const image = cover ? `<img class="textbook-cover" src="${text(cover)}" alt="${text(item.title)}封面" loading="lazy">` : '<div class="textbook-cover placeholder" aria-hidden="true">📚</div>'
  const reservation = currentReservation(item)
  const state = mode === 'reservation' ? reservation?.status ?? item.status : item.status
  const isSeller = item.seller_id === student()
  const isBuyer = reservation?.buyer_id === student()
  let actions = ''
  if (mode === 'reservation' && isBuyer && item.status === 'reserved' && reservation?.status === 'reserved') {
    actions = `<button type="button" class="secondary" data-book-act="cancel" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation.id)}">取消预约</button>`
  } else if (mode === 'mine' && isSeller && item.status === 'reserved') {
    actions = `<button type="button" class="secondary" data-book-act="release" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation?.id)}">释放预约</button><button type="button" data-book-act="confirm" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation?.id)}">确认已交接</button>`
  }
  const statusLabel = mode === 'reservation' ? reservationStatusLabels[String(state)] ?? textbookStatusLabels[String(state)] : textbookStatusLabels[String(state)]
  return `<article class="textbook-card" role="listitem">
    ${image}<div class="textbook-card-body"><div class="textbook-card-top"><span class="book-status status-${text(state)}">${text(statusLabel ?? state ?? '状态未知')}</span><strong>¥${text(item.price)}</strong></div>
      <button type="button" class="book-title" data-open-book="${text(item.id)}">${text(item.title)}</button>
      <p>${text(item.course_code)} · ${text(conditionLabels[item.condition] ?? item.condition)}</p><p>交接地点：${text(item.pickup_area)}</p>
      ${mode === 'mine' ? `<p>发布人：${text(demoNames[item.seller_id] ?? item.seller_id)}</p>${textbookSummary(item)}` : ''}
      ${mode === 'reservation' ? `<p>卖家：${text(demoNames[item.seller_id] ?? item.seller_id)}</p>${textbookSummary(item)}` : ''}
      ${actions ? `<div class="textbook-actions">${actions}</div>` : ''}
    </div></article>`
}

function textbookItems(container: string, items: Textbook[], mode: 'search' | 'mine' | 'reservation') {
  find(container).innerHTML = items.length ? items.map((item) => textbookCard(item, mode)).join('') : '<p class="notice">暂无符合条件的教材。</p>'
}

async function searchTextbooks() {
  const query = new URLSearchParams()
  const fields = values(find<HTMLFormElement>('textbook-search'))
  if (fields.query) query.set('query', String(fields.query))
  if (fields.status) query.set('status', String(fields.status))
  const suffix = query.size ? `?${query.toString()}` : ''
  const result = await textbookRequest<{ items: Textbook[] }>(suffix)
  textbookItems('textbook-results', result.items, 'search')
}

async function myTextbooks() {
  const result = await textbookRequest<{ items: Textbook[] }>(`/mine?student_id=${encodeURIComponent(student())}`)
  textbookItems('my-textbook-results', result.items, 'mine')
}

async function myTextbookReservations() {
  const result = await textbookRequest<{ items: TextbookReservationView[] }>(`/reservations?student_id=${encodeURIComponent(student())}`)
  const items: Textbook[] = result.items.map((reservation): Textbook => {
    const listing = reservation.listing ?? reservation.item
    if (listing) return { ...listing, reservation }
    const reservationId = reservation.reservation_id ?? reservation.id
    return {
      id: reservation.listing_id, seller_id: reservation.seller_id ?? '', title: reservation.title ?? '教材',
      course_code: reservation.course_code ?? '', price: reservation.price ?? 0, pickup_area: reservation.pickup_area ?? '',
      condition: '', status: reservation.listing_status ?? (reservation.reservation_status === 'completed' ? 'sold' : 'reserved'),
      reservation_id: reservationId, buyer_id: reservation.buyer_id,
      reservation_status: reservation.reservation_status ?? reservation.status,
      handover_summary: reservation.handover_summary,
      reservation: { ...reservation, id: reservationId, listing_id: reservation.listing_id, status: reservation.reservation_status ?? reservation.status },
    }
  })
  textbookItems('my-textbook-reservations', items, 'reservation')
}

async function openTextbook(id: number) {
  const result = await textbookRequest<{ item: Textbook }>(`/${id}`)
  selectedTextbook = result.item
  const item = selectedTextbook
  const reservation = currentReservation(item)
  const buyer = reservation?.buyer_id || item.buyer_id
  const isSeller = item.seller_id === student()
  const isBuyer = buyer === student()
  const controls = item.status === 'available' && !isSeller
    ? `<button type="button" data-detail-act="reserve" data-book-id="${text(item.id)}">预约当面交接</button>`
    : item.status === 'reserved' && isBuyer
      ? `<button type="button" class="secondary" data-detail-act="cancel" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation?.id)}">取消我的预约</button>`
      : item.status === 'reserved' && isSeller
        ? `<button type="button" class="secondary" data-detail-act="release" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation?.id)}">释放预约</button><button type="button" data-detail-act="confirm" data-book-id="${text(item.id)}" data-reservation-id="${text(reservation?.id)}">确认已交接</button>`
        : ''
  const cover = safeImage(item.cover_image)
  const image = cover ? `<img src="${text(cover)}" alt="${text(item.title)}封面">` : '<div class="detail-cover placeholder">📚</div>'
  find('textbook-detail').innerHTML = `<div class="detail-top"><h3>教材详情</h3><button type="button" class="secondary" id="close-textbook-detail">收起</button></div>
    <div class="textbook-detail-content">${image}<div><span class="book-status status-${text(item.status)}">${text(textbookStatusLabels[item.status] ?? item.status)}</span>
      <h3>${text(item.title)}</h3><p>${text(item.course_code)} · ${text(conditionLabels[item.condition] ?? item.condition)}${item.isbn ? ` · ISBN ${text(item.isbn)}` : ''}</p>
      <p class="book-price">¥${text(item.price)}</p><p>卖家：${text(demoNames[item.seller_id] ?? item.seller_id)}</p><p>校内交接地点：${text(item.pickup_area)}</p>
      ${textbookSummary(item)}<div class="textbook-actions">${controls}</div></div></div>`
  find('textbook-detail').hidden = false
  find<HTMLButtonElement>('close-textbook-detail').addEventListener('click', () => { find('textbook-detail').hidden = true })
}

async function textbookAction(actionName: string, id: number, reservationId?: number) {
  const item = selectedTextbook?.id === id ? selectedTextbook : null
  const reservation = item ? currentReservation(item) : null
  const rid = reservationId || reservation?.id
  if (actionName === 'reserve') await textbookRequest(`/${id}/reservations`, 'POST', { buyer_id: student() })
  else if (!rid || !Number.isFinite(rid)) throw Error('预约记录已更新，请刷新后重试。')
  else {
    const suffix = actionName === 'cancel' ? 'cancel' : actionName
    const actor = actionName === 'cancel' ? { buyer_id: student() } : { seller_id: student() }
    await textbookRequest(`/${id}/reservations/${rid}/${suffix}`, 'POST', actor)
  }
  await searchTextbooks()
  await Promise.all([myTextbooks(), myTextbookReservations()])
  await openTextbook(id)
}

form('textbook-search', 'textbook-search-status', async () => searchTextbooks())
form('textbook-create', 'textbook-create-status', async (element) => {
  const fields = values(element)
  await textbookRequest('', 'POST', { ...fields, seller_id: student(), price: Number(fields.price) })
  status('textbook-create-status', '教材已发布，可在「我的发布」中查看。')
  element.reset()
  await searchTextbooks()
  await myTextbooks()
})

find('refresh-my-textbooks').addEventListener('click', () => void myTextbooks())
find('refresh-textbook-reservations').addEventListener('click', () => void myTextbookReservations())

document.querySelectorAll<HTMLButtonElement>('[data-book-view]').forEach((button) => {
  button.addEventListener('click', async () => {
    activeTextbookView = button.dataset.bookView!
    for (const [name, target] of [['search', 'textbook-search-view'], ['mine', 'textbook-mine-view'], ['reservations', 'textbook-reservations-view']] as const) {
      find(target).hidden = activeTextbookView !== name
      document.querySelector(`[data-book-view="${name}"]`)!.setAttribute('aria-pressed', String(activeTextbookView === name))
    }
    find('textbook-detail').hidden = true
    try {
      if (activeTextbookView === 'search') await searchTextbooks()
      if (activeTextbookView === 'mine') await myTextbooks()
      if (activeTextbookView === 'reservations') await myTextbookReservations()
    } catch (error) {
      status(activeTextbookView === 'search' ? 'textbook-search-status' : activeTextbookView === 'mine' ? 'my-textbook-results' : 'my-textbook-reservations', error instanceof Error ? error.message : '教材加载失败。', true)
    }
  })
})

find('textbooks').addEventListener('click', async (event) => {
  const target = event.target as HTMLElement
  const detail = target.closest<HTMLButtonElement>('[data-open-book]')
  const actionButton = target.closest<HTMLButtonElement>('[data-book-act]')
  try {
    if (detail) await openTextbook(Number(detail.dataset.openBook))
    if (actionButton) {
      actionButton.disabled = true
      const rawId = actionButton.dataset.reservationId
      await textbookAction(actionButton.dataset.bookAct!, Number(actionButton.dataset.bookId), rawId ? Number(rawId) : undefined)
    }
  } catch (error) {
    status('textbook-search-status', error instanceof Error ? error.message : '教材操作未完成。', true)
  } finally {
    if (actionButton) actionButton.disabled = false
  }
})

find('textbook-detail').addEventListener('click', async (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-detail-act]')
  if (!button) return
  button.disabled = true
  try {
    const rawId = button.dataset.reservationId
    await textbookAction(button.dataset.detailAct!, Number(button.dataset.bookId), rawId ? Number(rawId) : undefined)
  } catch (error) {
    status('textbook-search-status', error instanceof Error ? error.message : '教材操作未完成。', true)
  } finally {
    button.disabled = false
  }
})

async function show(section: string) {
  for (const [id] of tabs) {
    find(id).hidden = section !== id
    document.querySelector(`[data-tab="${id}"]`)!.setAttribute('aria-pressed', String(section === id))
  }
  if (section === 'booking') await bookings()
  if (section === 'lost') {
    try {
      await searchLost()
    } catch (error) {
      status('lost-results', error instanceof Error ? error.message : '失物信息加载失败。', true)
    }
  }
  if (section === 'textbooks') {
    try {
      if (activeTextbookView === 'search') await searchTextbooks()
      if (activeTextbookView === 'mine') await myTextbooks()
      if (activeTextbookView === 'reservations') await myTextbookReservations()
    } catch (error) {
      status(activeTextbookView === 'search' ? 'textbook-search-status' : activeTextbookView === 'mine' ? 'my-textbook-results' : 'my-textbook-reservations', error instanceof Error ? error.message : '教材加载失败。', true)
    }
  }
}

document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((button) => {
  button.addEventListener('click', () => void show(button.dataset.tab!))
})

find('student').addEventListener('change', () => {
  find('schedule-results').replaceChildren()
  const active = document.querySelector<HTMLButtonElement>('[data-tab][aria-pressed="true"]')
  if (active?.dataset.tab) void show(active.dataset.tab)
})
void show('chat')
