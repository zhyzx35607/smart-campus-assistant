import {
  bookOfficeHourSlot, cancelOfficeHourAppointment, chat, createOfficeHourSlot, createStudySession,
  isOffline, joinStudySession, leaveStudySession, listOfficeHourAppointments, listOfficeHourSlots,
  listStudySessions, tool,
} from './api'
import type { OfficeHourAppointment, OfficeHourSlot, StudySession, Textbook, TextbookReservationView } from './api'
import type { ChatReply, Fields, Row } from './demo'
import { mountLostFound } from './lost_found'
import { mountClassTimetable } from './class_timetable'
import { mountExamStudyPlanner } from './exam_study_planner'
import { mountCourseworkDeadlines } from './coursework_deadlines'
import {
  assignmentOverdue, exportDeadlinesCalendar, filterAssignments, newAssignmentId, newAssignmentStepId,
  parseAssignmentCsv, validDateTime,
} from './assignment_planner'
import type { Assignment } from './assignment_planner'
import {
  exportCalendar, findStudySuggestions, mondayOf, newId, overlappingClasses, parseTimetableCsv,
  validTime,
} from './timetable_planner'
import type { ClassMeeting, PlannerData, StudySuggestion } from './timetable_planner'
import './style.css'

const tabs = [
  ['chat', '问答', '✦'],
  ['schedule', '课表', '▤'],
  ['planner', '自习计划', '◷'],
  ['exam-review', '考试复习', '▣'],
  ['coursework', '课程作业', '✓'],
  ['assignments', '事项日程', '◷'],
  ['class-calendar', '我的课表', '▣'],
  ['office-hours', '教师答疑', '◴'],
  ['classrooms', '空教室', '▦'],
  ['booking', '研讨间', '◷'],
  ['study-groups', '学习小组', '◎'],
  ['lost', '失物广场', '⌕'],
  ['textbooks', '二手教材', '📚'],
]

const text = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const localDate = new Date()
localDate.setMinutes(localDate.getMinutes() - localDate.getTimezoneOffset())
const today = localDate.toISOString().slice(0, 10)
const tomorrow = new Date(localDate.getTime() + 86_400_000).toISOString().slice(0, 10)
const nextHour = new Date()
nextHour.setHours(nextHour.getHours() + 1, 0, 0, 0)
const defaultStudyTime = new Date(nextHour.getTime() - nextHour.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
const plannerStorageKey = 'nebula-study-planner-v1'
const assignmentStoragePrefix = 'nebula-coursework-v1:'
const legacyAssignmentStorageKey = 'nebula-assignment-planner-v1'

interface AssignmentPlannerData {
  assignments: Assignment[]
}

function sampleDeadline(daysAhead: number, hour: number): string {
  const due = new Date()
  due.setDate(due.getDate() + daysAhead)
  due.setHours(hour, 0, 0, 0)
  return new Date(due.getTime() - due.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

function fictionalCoursework(): Assignment[] {
  const writingDue = sampleDeadline(2, 23)
  const examDue = sampleDeadline(5, 9)
  return [
    {
      id: 'sample-writing-reflection', title: '媒介观察短文', course: '数字媒介与社会', kind: 'assignment',
      dueAt: writingDue, deadline: writingDue.slice(0, 10), estimatedMinutes: 90, completedMinutes: 0,
      notes: '选一个日常平台功能，结合课堂概念进行分析。', priority: 4, completed: false,
      steps: [
        { id: 'sample-writing-notes', text: '记录三个观察例子', completed: false },
        { id: 'sample-writing-draft', text: '写出分析初稿', completed: false },
        { id: 'sample-writing-submit', text: '检查并提交', completed: false },
      ],
    },
    {
      id: 'sample-computing-exam', title: '期中复习', course: '计算思维', kind: 'exam',
      dueAt: examDue, deadline: examDue.slice(0, 10), estimatedMinutes: 120, completedMinutes: 0,
      notes: '复习课堂练习和算法基础。', priority: 3, completed: false,
      steps: [
        { id: 'sample-computing-review', text: '整理错题', completed: false },
        { id: 'sample-computing-practice', text: '完成一套练习题', completed: false },
      ],
    },
  ]
}

function loadAssignmentPlanner(studentId: string): AssignmentPlannerData {
  try {
    const saved = localStorage.getItem(assignmentStoragePrefix + encodeURIComponent(studentId))
    if (saved) {
      const data = JSON.parse(saved) as AssignmentPlannerData
      if (Array.isArray(data.assignments)) return { assignments: data.assignments }
    }
    if (studentId === 'demo-001') {
      const legacy = localStorage.getItem(legacyAssignmentStorageKey)
      if (legacy) {
        const data = JSON.parse(legacy) as { assignments?: Assignment[] }
        if (Array.isArray(data.assignments)) {
          return {
            assignments: data.assignments.map((item) => ({
              ...item,
              kind: item.kind ?? 'assignment',
              course: item.course ?? '',
              dueAt: item.dueAt ?? `${item.deadline}T23:59`,
              steps: item.steps ?? [],
              priority: item.priority ?? 3,
              completed: item.completed ?? item.completedMinutes >= item.estimatedMinutes,
            })),
          }
        }
      }
    }
  } catch {
    // Keep a fresh student agenda available when local storage is unavailable.
  }
  return { assignments: studentId === 'demo-001' ? fictionalCoursework() : [] }
}

let assignmentOwner = 'demo-001'
const assignmentPlanner = loadAssignmentPlanner(assignmentOwner)
const saveAssignmentPlanner = () => {
  try {
    localStorage.setItem(assignmentStoragePrefix + encodeURIComponent(assignmentOwner), JSON.stringify(assignmentPlanner))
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
      <button type="button" class="secondary hero-office-link" data-open-office>我的教师预约</button>
    </section>
    <nav aria-label="校园服务">${tabs.map(([id, name, symbol]) =>
      `<button type="button" data-tab="${id}" aria-controls="${id}"><span aria-hidden="true">${symbol}</span>${name}</button>`,
    ).join('')}</nav>
    <section class="panel" id="chat">
      <section class="home-review" aria-labelledby="home-review-heading">
        <h2 id="home-review-heading">今日复习清单</h2>
        <div id="today-review-list" class="today-review-list" aria-live="polite"></div>
      </section>
      <section class="home-coursework" id="home-coursework" aria-label="课程作业截止事项"></section>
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
    <section class="panel" id="exam-review" hidden>
      <h2>考试复习计划</h2>
      <p class="planner-intro">选择个人课程，填写考试日期、复习章节和每周可用时间。计划独立保存，可随时调整未完成任务。</p>
      <div id="exam-review-app"></div>
    </section>
    <section class="panel" id="coursework" hidden>
      <div id="coursework-app"></div>
    </section>
    <section class="panel" id="assignments" hidden>
      <h2>综合事项日程</h2>
      <p class="planner-intro">此工具用于拆分个人事项和导出日历。课程作业截止请在“课程作业”中管理，考试复习请在“考试复习”中管理。</p>
      <form id="assignment-form" class="fields assignment-entry">
        <label>课程<input name="course" list="assignment-courses" maxlength="100" required placeholder="选择或输入课程"><datalist id="assignment-courses"></datalist></label>
        <label>事项<input name="title" maxlength="120" required placeholder="例如：实验报告"></label>
        <label>类型<select name="kind"><option value="assignment">作业</option><option value="exam">考试</option></select></label>
        <label>截止日期和时间<input name="dueAt" type="datetime-local" required value="${defaultStudyTime}"></label>
        <label>预计用时（分钟）<input name="estimated_minutes" type="number" min="1" step="1" required placeholder="例如 90"></label>
        <label>优先级<select name="priority"><option value="1">1 · 较低</option><option value="2">2</option><option value="3" selected>3 · 普通</option><option value="4">4</option><option value="5">5 · 最高</option></select></label>
        <label class="wide">备注（可选）<textarea name="notes" maxlength="1000" rows="2" placeholder="提交要求、复习范围等"></textarea></label>
        <label class="wide">检查清单（每行一步，可选）<textarea name="steps" maxlength="1200" rows="3" placeholder="整理资料&#10;完成初稿&#10;检查并提交"></textarea></label>
        <button>添加到日程</button>
      </form>
      <form id="assignment-import" class="planner-import">
        <label>导入课程作业 CSV<input type="file" name="assignments" accept=".csv,text/csv" required></label>
        <button class="secondary">导入 CSV（替换当前学号的清单）</button>
      </form>
      <div id="assignment-status" role="status" aria-live="polite"></div>
      <div class="assignment-toolbar">
        <label>显示<select id="assignment-filter"><option value="upcoming">即将到期</option><option value="overdue">已逾期</option><option value="completed">已完成</option></select></label>
        <div class="assignment-actions">
          <button type="button" class="secondary" id="export-assignment-calendar">导出已选择截止事项 (.ics)</button>
        </div>
      </div>
      <p class="agenda-hint">勾选要导出的截止事项。日程会包含对应的截止时间。</p>
      <div id="assignment-list" class="results"></div>
    </section>
    <section class="panel" id="class-calendar" hidden></section>
    <section class="panel" id="office-hours" hidden>
      <div class="subheading office-heading"><div><h2>教师答疑预约</h2><p>查看教师发布的课程答疑时段，也可以取消尚未开始的预约。</p></div>
        <div class="office-view-toggle" aria-label="答疑预约视图">
          <button type="button" class="secondary" data-office-view="student" aria-pressed="true">学生预约</button>
          <button type="button" class="secondary" data-office-view="instructor" aria-pressed="false">教师管理</button>
        </div>
      </div>
      <div id="office-student-view">
        <form id="office-slot-search" class="fields office-search">
          <label>课程代码或课程名称<input name="course_code" maxlength="100" placeholder="例如 CS201 或 数据结构"></label>
          <button>查找可预约时段</button>
        </form>
        <div id="office-slots" class="office-list" role="list" aria-live="polite"></div>
        <div id="office-student-status" role="status" aria-live="polite"></div>
        <div class="subheading"><div><h3>我的即将到来的教师预约</h3><p>当前学生：<span id="office-student-name">demo-001</span></p></div><button type="button" class="secondary" id="refresh-office-student">刷新</button></div>
        <div id="office-student-appointments" class="office-list" role="list" aria-live="polite"></div>
      </div>
      <div id="office-instructor-view" hidden>
        <p class="planner-intro">发布可预约时间后，学生可以按课程查找。演示教师身份可以自行填写。</p>
        <form id="office-slot-create" class="fields office-create">
          <label>教师编号<input name="instructor_id" value="instructor-001" maxlength="32" required></label>
          <label>教师姓名<input name="instructor_name" value="周老师" maxlength="100" required></label>
          <label>课程代码<input name="course_code" maxlength="40" placeholder="例如 CS201" required></label>
          <label>课程名称<input name="course_title" maxlength="100" placeholder="例如 数据结构" required></label>
          <label>日期<input name="date" type="date" value="${tomorrow}" required></label>
          <label>开始时间<input name="start" type="time" value="14:00" required></label>
          <label>结束时间<input name="end" type="time" value="14:30" required></label>
          <label>地点<input name="location" maxlength="100" placeholder="例如 理科楼 302" required></label>
          <label class="wide">备注（可选）<textarea name="notes" maxlength="500" rows="2" placeholder="例如 请带上作业草稿"></textarea></label>
          <button>发布答疑时段</button>
        </form>
        <div id="office-instructor-status" role="status" aria-live="polite"></div>
        <div class="subheading"><div><h3>我的可预约时段</h3><p>刚发布的时段会出现在学生的课程搜索结果中。</p></div><button type="button" class="secondary" id="refresh-office-instructor">刷新</button></div>
        <div id="office-instructor-slots" class="office-list" role="list" aria-live="polite"></div>
        <div class="subheading"><h3>即将到来的学生预约</h3></div>
        <div id="office-instructor-appointments" class="office-list" role="list" aria-live="polite"></div>
      </div>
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
    <section class="panel" id="study-groups" hidden>
      <div class="subheading study-groups-heading"><div><h2>课程自习小组</h2><p>找到同一门课、时间合适的同学，一起开始自习。</p></div>
        <button type="button" class="secondary" id="refresh-study-groups">刷新</button>
      </div>
      <form id="study-group-search" class="fields study-group-search">
        <label>搜索课程、地点或备注<input name="query" maxlength="100" placeholder="例如：数据结构"></label>
        <button>搜索小组</button>
      </form>
      <div id="study-group-results" class="study-group-list" role="list" aria-live="polite"></div>
      <div id="study-group-action" role="status" aria-live="polite"></div>
      <form id="study-group-create" class="fields study-group-create">
        <h3 class="wide">发起自习</h3>
        <label>课程<input name="course" maxlength="100" required placeholder="例如：数据结构"></label>
        <label>自习时间<input name="starts_at" type="datetime-local" value="${defaultStudyTime}" required></label>
        <label>自习地点<input name="location" maxlength="100" required placeholder="例如：图书馆二楼"></label>
        <label>人数上限<input name="capacity" type="number" min="2" max="30" value="4" required></label>
        <label class="wide">备注（可选）<textarea name="note" maxlength="500" rows="2" placeholder="例如：复习第三章习题"></textarea></label>
        <button>发布自习小组</button>
      </form>
    </section>
    <section class="panel" id="lost" hidden>
      <h2>失物广场</h2>
      <div id="lost-app"></div>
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
mountClassTimetable(find('class-calendar'))
find('class-calendar').insertAdjacentHTML('afterbegin', `<div class="course-office-link"><div><strong>需要课程答疑？</strong><p>从课表中选择一门课，查看教师发布的答疑时间。</p></div>
  <label>选择课程<select id="course-office-picker"><option value="">从我的课表选择</option></select></label>
  <button type="button" class="secondary" id="open-course-office">查找教师答疑</button></div>`)
const student = () => find<HTMLInputElement>('student').value.trim() || 'demo-001'
const examReview = mountExamStudyPlanner(find('exam-review-app'), find('today-review-list'), student)
const coursework = mountCourseworkDeadlines(find('home-coursework'), find('coursework-app'), student, () => void show('coursework'))
const lostFound = mountLostFound(find('lost-app'), student)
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

async function refreshAssignmentCourses() {
  const owner = assignmentOwner
  const list = find<HTMLDataListElement>('assignment-courses')
  try {
    const result = await tool('query_course_schedule', { student_id: owner })
    if (owner !== assignmentOwner || owner !== student()) return
    const courses = new Map<string, string>()
    for (const row of result.items ?? []) {
      const name = String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim()
      if (name) courses.set(name, String(row.id ?? name))
    }
    list.innerHTML = [...courses.keys()].sort((a, b) => a.localeCompare(b))
      .map((course) => `<option value="${text(course)}"></option>`).join('')
    list.dataset.courseIds = JSON.stringify(Object.fromEntries(courses))
    let linked = false
    for (const assignment of assignmentPlanner.assignments) {
      const courseId = courses.get(assignment.course ?? '')
      if (courseId && assignment.courseId !== courseId) {
        assignment.courseId = courseId
        linked = true
      }
    }
    if (linked) saveAssignmentPlanner()
  } catch {
    if (owner === assignmentOwner && owner === student()) {
      list.replaceChildren()
      list.dataset.courseIds = '{}'
    }
  }
}

function renderAssignmentPlanner() {
  const filter = find<HTMLSelectElement>('assignment-filter').value as 'upcoming' | 'overdue' | 'completed'
  const assignments = filterAssignments(assignmentPlanner.assignments, filter)
  const list = find('assignment-list')
  list.innerHTML = assignments.length ? assignments.map((assignment) => {
    const dueAt = assignment.dueAt ?? `${assignment.deadline}T23:59`
    const steps = assignment.steps ?? []
    const overdue = assignmentOverdue(assignment)
    const selected = !assignment.completed ? 'checked' : ''
    return `<article class="result assignment-card ${overdue ? 'is-overdue' : ''} ${assignment.completed ? 'is-completed' : ''}" data-assignment="${text(assignment.id)}" data-course-id="${text(assignment.courseId ?? '')}">
      <div class="assignment-card-head">
        <label class="assignment-export"><input type="checkbox" data-export-assignment="${text(assignment.id)}" ${selected} aria-label="导出${text(assignment.title)}截止事项"></label>
        <div class="assignment-card-title"><span class="assignment-kind">${assignment.kind === 'exam' ? '考试' : '作业'}</span><h3>${text(assignment.title)}</h3><p>${text(assignment.course || '未关联课程')} · <time>${text(dueAt.replace('T', ' '))}</time> · 预计 ${text(assignment.estimatedMinutes)} 分钟</p></div>
        ${overdue ? '<strong class="assignment-status overdue-label">已逾期</strong>' : assignment.completed ? '<strong class="assignment-status done-label">已完成</strong>' : ''}
      </div>
      <div class="assignment-card-controls"><label>优先级<select data-assignment-field="priority" aria-label="${text(assignment.title)}优先级">${[1, 2, 3, 4, 5].map((value) => `<option value="${value}" ${value === (assignment.priority ?? 3) ? 'selected' : ''}>${value}${value === 5 ? ' · 最高' : value === 1 ? ' · 较低' : ''}</option>`).join('')}</select></label>
        <button type="button" class="secondary" data-assignment-complete="${text(assignment.id)}">${assignment.completed ? '恢复为未完成' : '标记完成'}</button></div>
      ${assignment.notes ? `<p class="assignment-notes">${text(assignment.notes)}</p>` : ''}
      <div class="assignment-steps"><strong>下一步 · ${steps.filter((step) => step.completed).length}/${steps.length}</strong>
        ${steps.length ? `<ul>${steps.map((step, index) => `<li><input type="checkbox" data-step-complete="${text(step.id)}" ${step.completed ? 'checked' : ''} aria-label="${text(assignment.title)}：完成步骤 ${text(step.text)}" ${assignment.completed ? 'disabled' : ''}><input type="text" data-step-text="${text(step.id)}" value="${text(step.text)}" maxlength="160" aria-label="${text(assignment.title)}：检查清单步骤 ${index + 1}" ${assignment.completed ? 'disabled' : ''}><button type="button" class="step-remove" data-step-remove="${text(step.id)}" aria-label="${text(assignment.title)}：删除步骤 ${index + 1}" ${assignment.completed ? 'disabled' : ''}>删除</button></li>`).join('')}</ul>` : '<p class="assignment-empty-steps">还没有步骤，可以添加一个具体的下一步。</p>'}
        <button type="button" class="secondary add-assignment-step" data-step-add="${text(assignment.id)}" ${assignment.completed ? 'disabled' : ''}>添加一步</button>
      </div>
    </article>`
  }).join('') : `<p class="notice">${filter === 'overdue' ? '没有逾期事项。' : filter === 'completed' ? '还没有已完成事项。' : '没有即将到期的事项。可在上方添加作业或考试。'}</p>`
}

renderAssignmentPlanner()
void refreshAssignmentCourses()

form('assignment-form', 'assignment-status', async (element) => {
  const fields = Object.fromEntries(new FormData(element))
  const title = String(fields.title ?? '').trim()
  const course = String(fields.course ?? '').trim()
  const dueAt = String(fields.dueAt ?? '')
  const estimatedMinutes = Number(fields.estimated_minutes)
  const priority = Number(fields.priority)
  if (!course || !title || !validDateTime(dueAt) || !Number.isInteger(estimatedMinutes) || estimatedMinutes < 1 || !Number.isInteger(priority) || priority < 1 || priority > 5) {
    throw Error('请填写课程、事项、有效截止时间和正整数预计分钟数。')
  }
  const date = dueAt.slice(0, 10)
  let courseIds: Record<string, string> = {}
  try { courseIds = JSON.parse(find<HTMLDataListElement>('assignment-courses').dataset.courseIds ?? '{}') as Record<string, string> } catch { /* no course records loaded */ }
  const steps = String(fields.steps ?? '').split(/\r?\n/).map((step) => step.trim()).filter(Boolean)
  assignmentPlanner.assignments.push({
    id: newAssignmentId(), title, course, courseId: courseIds[course], kind: String(fields.kind),
    deadline: date, dueAt, estimatedMinutes, completedMinutes: 0,
    notes: String(fields.notes ?? '').trim(), priority, completed: false,
    steps: steps.map((step) => ({ id: newAssignmentStepId(), text: step, completed: false })),
  })
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', '已添加到课程日程。')
  element.reset()
  element.querySelector<HTMLInputElement>('[name="dueAt"]')!.value = defaultStudyTime
})

form('assignment-import', 'assignment-status', async (element) => {
  const owner = assignmentOwner
  const file = new FormData(element).get('assignments')
  if (!(file instanceof File) || !file.size) throw Error('请选择课程作业 CSV 文件。')
  const assignments = parseAssignmentCsv(await file.text())
  if (owner !== assignmentOwner) throw Error('学号已切换，请为当前学号重新导入。')
  assignmentPlanner.assignments = assignments
  await refreshAssignmentCourses()
  saveAssignmentPlanner()
  renderAssignmentPlanner()
  status('assignment-status', `已导入 ${assignmentPlanner.assignments.length} 项课程作业。`)
  element.reset()
})

find('assignment-filter').addEventListener('change', renderAssignmentPlanner)
find('assignment-list').addEventListener('change', (event) => {
  const target = event.target as HTMLInputElement | HTMLSelectElement
  const row = target.closest<HTMLElement>('[data-assignment]')
  const assignment = assignmentPlanner.assignments.find((item) => item.id === row?.dataset.assignment)
  if (!assignment) return
  if (target.matches('[data-assignment-field="priority"]')) assignment.priority = Number(target.value)
  else if (target.matches('[data-export-assignment]')) return
  else {
    const stepId = target.dataset.stepComplete ?? target.dataset.stepText
    const step = assignment.steps?.find((item) => item.id === stepId)
    if (!step) return
    if (target.matches('[data-step-complete]')) step.completed = (target as HTMLInputElement).checked
    else {
      step.text = target.value.trim() || '未命名步骤'
      saveAssignmentPlanner()
      return
    }
  }
  saveAssignmentPlanner()
  renderAssignmentPlanner()
})

find('assignment-list').addEventListener('click', (event) => {
  const target = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-assignment-complete], [data-step-add], [data-step-remove]')
  if (!target) return
  const row = target.closest<HTMLElement>('[data-assignment]')
  const assignment = assignmentPlanner.assignments.find((item) => item.id === row?.dataset.assignment)
  if (!assignment) return
  if (target.dataset.assignmentComplete) assignment.completed = !assignment.completed
  else if (target.dataset.stepAdd) assignment.steps = [...(assignment.steps ?? []), { id: newAssignmentStepId(), text: '', completed: false }]
  else if (target.dataset.stepRemove) assignment.steps = (assignment.steps ?? []).filter((step) => step.id !== target.dataset.stepRemove)
  saveAssignmentPlanner()
  renderAssignmentPlanner()
})

find('export-assignment-calendar').addEventListener('click', () => {
  const selectedIds = Array.from(find('assignment-list').querySelectorAll<HTMLInputElement>('[data-export-assignment]:checked'))
    .map((input) => input.dataset.exportAssignment!).filter(Boolean)
  if (!selectedIds.length) {
    status('assignment-status', '请先选择要导出的截止事项。', true)
    return
  }
  const selectedAssignments = assignmentPlanner.assignments.filter((item) => selectedIds.includes(item.id))
  const calendar = exportDeadlinesCalendar(selectedAssignments, selectedIds)
  const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'coursework-deadlines.ics'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  status('assignment-status', `已导出 ${selectedIds.length} 个截止事项。`)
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

function renderStudySession(session: StudySession) {
  const startsAt = new Date(session.starts_at)
  const time = Number.isNaN(startsAt.getTime())
    ? session.starts_at
    : startsAt.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  const statusLabel = session.status === 'full' ? '人数已满' : '招募中'
  const action = session.joined_by_me
    ? `<button type="button" class="secondary" data-study-action="leave" data-session-id="${session.id}">退出小组</button>`
    : session.status === 'open'
      ? `<button type="button" data-study-action="join" data-session-id="${session.id}">加入小组</button>`
      : ''
  return `<article class="study-session-card" role="listitem">
    <div class="study-session-title"><h3>${text(session.course)}</h3><span class="study-session-status" data-status="${text(session.status)}">${statusLabel}</span></div>
    <dl class="study-session-details">
      <div><dt>时间</dt><dd>${text(time)}</dd></div>
      <div><dt>地点</dt><dd>${text(session.location)}</dd></div>
      <div><dt>参与人数</dt><dd>${session.participant_count} / ${session.capacity} 人</dd></div>
    </dl>
    ${session.note ? `<p class="study-session-note">${text(session.note)}</p>` : ''}
    ${action ? `<div class="study-session-actions">${action}</div>` : ''}
  </article>`
}

async function studyGroups(query?: string) {
  try {
    const search = find<HTMLFormElement>('study-group-search').querySelector<HTMLInputElement>('[name="query"]')!
    const result = await listStudySessions(student(), query ?? search.value)
    find('study-group-results').innerHTML = result.items.length
      ? result.items.map(renderStudySession).join('')
      : '<p class="notice">没有符合条件的自习小组。</p>'
  } catch (error) {
    status('study-group-results', error instanceof Error ? error.message : '自习小组加载失败。', true)
  }
}

form('study-group-search', 'study-group-action', async (element) => {
  await studyGroups(String(new FormData(element).get('query') ?? ''))
})

form('study-group-create', 'study-group-action', async (element) => {
  const fields = values(element)
  fields.starts_at = new Date(String(fields.starts_at)).toISOString()
  await createStudySession({ ...fields, student_id: student() })
  status('study-group-action', '自习小组已发布。')
  await studyGroups('')
})

find('refresh-study-groups').addEventListener('click', () => void studyGroups())
find('study-group-results').addEventListener('click', async (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('button[data-study-action]')
  if (!button) return
  button.disabled = true
  try {
    const sessionId = Number(button.dataset.sessionId)
    if (button.dataset.studyAction === 'join') {
      await joinStudySession(sessionId, student())
      status('study-group-action', '已加入自习小组。')
    } else {
      await leaveStudySession(sessionId, student())
      status('study-group-action', '已退出自习小组。')
    }
    await studyGroups()
  } catch (error) {
    status('study-group-action', error instanceof Error ? error.message : '操作未完成。', true)
  } finally {
    button.disabled = false
  }
})

let officeView: 'student' | 'instructor' = 'student'

function officeDetails(slot: OfficeHourSlot) {
  return `<dl class="office-details">
    <div><dt>教师</dt><dd>${text(slot.instructor_name)} · ${text(slot.instructor_id)}</dd></div>
    <div><dt>时间</dt><dd><time>${text(slot.date)} ${text(slot.start)}–${text(slot.end)}</time></dd></div>
    <div><dt>地点</dt><dd>${text(slot.location)}</dd></div>
  </dl>${slot.notes ? `<p class="office-notes">${text(slot.notes)}</p>` : ''}`
}

function officeSlotCard(slot: OfficeHourSlot, bookedForStudent = false, appointmentId?: number) {
  const action = bookedForStudent
    ? `<button type="button" class="secondary" data-office-cancel="${text(appointmentId)}">取消预约</button>`
    : slot.status === 'booked'
      ? `<span class="office-label">已预约</span>`
      : `<button type="button" data-office-book="${text(slot.id)}">预约此时段</button>`
  return `<article class="office-card" role="listitem">
    <div class="office-card-heading"><div><h3>${text(slot.course_title || slot.course_code)}</h3><p>${text(slot.course_code)}</p></div><span class="office-label">${bookedForStudent ? '已预约' : '可预约'}</span></div>
    ${officeDetails(slot)}${action}
  </article>`
}

function normalizeOfficeAppointment(value: OfficeHourAppointment): { slot: OfficeHourSlot; appointmentId: number; studentId: string } {
  const appointment = value as OfficeHourAppointment & { slot?: OfficeHourSlot; slot_id?: number }
  const slot = appointment.slot ?? appointment
  return {
    slot: { ...slot, id: Number(slot.id ?? appointment.slot_id ?? appointment.id) },
    appointmentId: Number(appointment.appointment_id ?? appointment.id),
    studentId: appointment.student_id,
  }
}

async function loadStudentOfficeHours() {
  find('office-student-name').textContent = student()
  find('office-student-status').replaceChildren()
  try {
    const course = find<HTMLFormElement>('office-slot-search').elements.namedItem('course_code') as HTMLInputElement
    const [slots, appointments] = await Promise.all([
      listOfficeHourSlots({ course_code: course.value }),
      listOfficeHourAppointments({ student_id: student() }),
    ])
    find('office-slots').innerHTML = slots.items.length
      ? slots.items.map((slot) => officeSlotCard(slot)).join('')
      : '<p class="notice">没有匹配的可预约时段。试试其他课程代码，或稍后再查看。</p>'
    find('office-student-appointments').innerHTML = appointments.items.length
      ? appointments.items.map((item) => {
        const normalized = normalizeOfficeAppointment(item)
        return officeSlotCard(normalized.slot, true, normalized.appointmentId)
      }).join('')
      : '<p class="notice">暂无即将到来的教师预约。</p>'
  } catch (error) {
    status('office-student-status', error instanceof Error ? error.message : '教师答疑信息加载失败。', true)
  }
}

async function loadInstructorOfficeHours() {
  const instructorId = find<HTMLFormElement>('office-slot-create').elements.namedItem('instructor_id') as HTMLInputElement
  find('office-instructor-status').replaceChildren()
  try {
    const [slots, appointments] = await Promise.all([
      listOfficeHourSlots({ instructor_id: instructorId.value.trim() }),
      listOfficeHourAppointments({ instructor_id: instructorId.value.trim() }),
    ])
    find('office-instructor-slots').innerHTML = slots.items.length
      ? slots.items.map((slot) => `<article class="office-card" role="listitem">
        <div class="office-card-heading"><div><h3>${text(slot.course_title || slot.course_code)}</h3><p>${text(slot.course_code)}</p></div><span class="office-label">${slot.status === 'booked' ? `已预约 · ${text(slot.student_id ?? '')}` : '可预约'}</span></div>
        <dl class="office-details"><div><dt>时间</dt><dd><time>${text(slot.date)} ${text(slot.start)}–${text(slot.end)}</time></dd></div><div><dt>地点</dt><dd>${text(slot.location)}</dd></div></dl>
        ${slot.notes ? `<p class="office-notes">${text(slot.notes)}</p>` : ''}</article>`).join('')
      : '<p class="notice">还没有可预约的时段。使用上方表单发布一个答疑时间。</p>'
    find('office-instructor-appointments').innerHTML = appointments.items.length
      ? appointments.items.map((item) => {
        const normalized = normalizeOfficeAppointment(item)
        return `<article class="office-card" role="listitem"><div class="office-card-heading"><div><h3>${text(normalized.slot.course_title || normalized.slot.course_code)}</h3><p>${text(normalized.slot.course_code)}</p></div><span class="office-label">学生 ${text(normalized.studentId)}</span></div>
          <dl class="office-details"><div><dt>时间</dt><dd><time>${text(normalized.slot.date)} ${text(normalized.slot.start)}–${text(normalized.slot.end)}</time></dd></div><div><dt>地点</dt><dd>${text(normalized.slot.location)}</dd></div></dl>
        </article>`
      }).join('')
      : '<p class="notice">暂无即将到来的学生预约。</p>'
  } catch (error) {
    status('office-instructor-status', error instanceof Error ? error.message : '教师时段加载失败。', true)
  }
}

form('office-slot-search', 'office-student-status', async () => {
  await loadStudentOfficeHours()
})

form('office-slot-create', 'office-instructor-status', async (element) => {
  const fields = values(element)
  if (String(fields.start) >= String(fields.end)) throw Error('结束时间必须晚于开始时间。')
  await createOfficeHourSlot(fields)
  await loadInstructorOfficeHours()
  status('office-instructor-status', '答疑时段已发布。')
})

function setOfficeView(view: 'student' | 'instructor', reload = true) {
  officeView = view
  find('office-student-view').hidden = view !== 'student'
  find('office-instructor-view').hidden = view !== 'instructor'
  document.querySelectorAll<HTMLButtonElement>('[data-office-view]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.officeView === view))
  })
  if (reload) {
    if (view === 'student') void loadStudentOfficeHours()
    else void loadInstructorOfficeHours()
  }
}

document.querySelectorAll<HTMLButtonElement>('[data-office-view]').forEach((button) => {
  button.addEventListener('click', () => setOfficeView(button.dataset.officeView as 'student' | 'instructor'))
})

find('refresh-office-student').addEventListener('click', () => void loadStudentOfficeHours())
find('refresh-office-instructor').addEventListener('click', () => void loadInstructorOfficeHours())

find('office-slots').addEventListener('click', async (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-office-book]')
  if (!button) return
  button.disabled = true
  try {
    await bookOfficeHourSlot(Number(button.dataset.officeBook), student())
    await loadStudentOfficeHours()
    status('office-student-status', '答疑时段已预约。')
  } catch (error) {
    status('office-student-status', error instanceof Error ? error.message : '预约未完成。', true)
  } finally {
    button.disabled = false
  }
})

find('office-student-appointments').addEventListener('click', async (event) => {
  const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-office-cancel]')
  if (!button) return
  button.disabled = true
  try {
    await cancelOfficeHourAppointment(Number(button.dataset.officeCancel), student())
    await loadStudentOfficeHours()
    status('office-student-status', '教师预约已取消。')
  } catch (error) {
    status('office-student-status', error instanceof Error ? error.message : '取消未完成。', true)
  } finally {
    button.disabled = false
  }
})

function syncCourseOfficePicker() {
  const picker = find<HTMLSelectElement>('course-office-picker')
  const selected = picker.value
  const courses = Array.from(find('class-calendar').querySelectorAll('.ct-meeting strong'))
    .map((heading) => heading.textContent?.trim() ?? '').filter(Boolean)
  picker.replaceChildren(new Option('从我的课表选择', ''))
  for (const course of [...new Set(courses)]) picker.add(new Option(course, course))
  if (courses.includes(selected)) picker.value = selected
}

find('open-course-office').addEventListener('click', () => {
  syncCourseOfficePicker()
  const course = find<HTMLFormElement>('office-slot-search').elements.namedItem('course_code') as HTMLInputElement
  course.value = find<HTMLSelectElement>('course-office-picker').value
  setOfficeView('student', false)
  void show('office-hours')
})

find('course-office-picker').addEventListener('focus', syncCourseOfficePicker)
document.querySelector<HTMLButtonElement>('[data-open-office]')!.addEventListener('click', () => {
  setOfficeView('student', false)
  void show('office-hours')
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

async function show(section: string) {
  for (const [id] of tabs) {
    find(id).hidden = section !== id
    document.querySelector(`[data-tab="${id}"]`)!.setAttribute('aria-pressed', String(section === id))
  }
  if (section === 'booking') await bookings()
  if (section === 'chat' || section === 'coursework') await coursework.refresh()
  if (section === 'office-hours') {
    if (officeView === 'student') await loadStudentOfficeHours()
    else await loadInstructorOfficeHours()
  }
  if (section === 'study-groups') await studyGroups()
  if (section === 'exam-review') await examReview.refresh()
  if (section === 'assignments') {
    assignmentOwner = student()
    assignmentPlanner.assignments = loadAssignmentPlanner(assignmentOwner).assignments
    renderAssignmentPlanner()
    await refreshAssignmentCourses()
  }
  if (section === 'lost') {
    try {
      await lostFound.refresh()
    } catch (error) {
      const message = error instanceof Error ? error.message : '失物信息加载失败。'
      find('lf-message').innerHTML = `<p class="notice error">${text(message)}</p>`
    }
  }
  const url = new URL(location.href)
  if (section === 'lost') url.searchParams.set('route', 'lost-found')
  else if (section === 'class-calendar') url.searchParams.set('route', 'class-timetable')
  else if (section === 'office-hours') url.searchParams.set('route', 'office-hours')
  else if (['lost-found', 'class-timetable', 'office-hours'].includes(url.searchParams.get('route') ?? '')) url.searchParams.delete('route')
  history.replaceState(null, '', url)
}

document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((button) => {
  button.addEventListener('click', () => void show(button.dataset.tab!))
})

find('student').addEventListener('change', () => {
  find('schedule-results').replaceChildren()
  assignmentOwner = student()
  assignmentPlanner.assignments = loadAssignmentPlanner(assignmentOwner).assignments
  renderAssignmentPlanner()
  const active = document.querySelector<HTMLButtonElement>('[data-tab][aria-pressed="true"]')
  if (active?.dataset.tab) void show(active.dataset.tab)
  else {
    void examReview.refresh()
    void coursework.refresh()
  }
})
const initialRoute = new URLSearchParams(location.search).get('route')
void show(initialRoute === 'lost-found' ? 'lost' : initialRoute === 'class-timetable' ? 'class-calendar' : initialRoute === 'office-hours' ? 'office-hours' : 'chat')
