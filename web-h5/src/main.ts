import {
  chat, courseCalendarDownloadHref, createStudySession, createStudyGapPlan, deleteStudyGapPlan,
  findAvailableRooms, isOffline,
  joinStudySession, leaveStudySession, listStudyGapPlans, listStudySessions, updateStudyGapPlan, tool,
} from './api'
import type {
  StudyGapConflict, StudyGapDay, StudyGapPlan, StudySession, Textbook, TextbookReservationView,
} from './api'
import type { ChatReply, Fields, Row } from './demo'
import { mountLostFound } from './lost_found'
import { mountClassTimetable } from './class_timetable'
import { mountExamStudyPlanner } from './exam_study_planner'
import { mountExamItinerary } from './exam_itinerary'
import { mountCourseworkDeadlines } from './coursework_deadlines'
import { mountCourseFiles } from './course_files'
import { mountCourseNotes } from './course_notes'
import { mountStudySessions } from './study_sessions'
import { mountGradePlanner } from './grade_planner_ui'
import { mountCampusEvents } from './campus_events'
import {
  assignmentOverdue, exportDeadlinesCalendar, filterAssignments, newAssignmentId, newAssignmentStepId,
  parseAssignmentCsv, validDate, validDateTime,
} from './assignment_planner'
import type { Assignment } from './assignment_planner'
import { exportStudyGapPlansCalendar } from './semester_calendar'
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
  ['study-sessions', '复习安排', '✓'],
  ['exam-review', '考试复习', '▣'],
  ['exam-itinerary', '考试行程', '▣'],
  ['coursework', '课程作业', '✓'],
  ['course-files', '课程资料', '▤'],
  ['course-notes', '课程笔记', '▤'],
  ['grade-planner', '成绩目标', '▣'],
  ['assignments', '事项日程', '◷'],
  ['class-calendar', '我的课表', '▣'],
  ['classrooms', '空教室', '▦'],
  ['booking', '研讨间', '◷'],
  ['study-groups', '学习小组', '◎'],
  ['campus-events', '校园活动', '✦'],
  ['lost', '失物广场', '⌕'],
  ['textbooks', '二手教材', '📚'],
]

const text = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const localDate = new Date()
localDate.setMinutes(localDate.getMinutes() - localDate.getTimezoneOffset())
const today = localDate.toISOString().slice(0, 10)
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
let selectedAssignmentIds = new Set(assignmentPlanner.assignments.filter((item) => !item.completed).map((item) => item.id))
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
const launchStudentId = new URLSearchParams(location.hash.slice(1)).get('student_id')?.trim() || 'demo-001'
app.innerHTML = `
  <header class="site-header"><div class="header-inner">
    <div class="identity"><span class="mark" aria-hidden="true">✦</span><div><strong>星云大学</strong><span>Nebula University</span></div></div>
    <span class="mode"><i></i>${isOffline ? '离线演示' : '后端已配置'}</span>
  </div></header>
  <main>
    <section class="hero"><div><h1>校园助手</h1><p>查规章、看课表、找教室，办理日常校务。</p></div>
      <label>学号<input id="student" value="${text(launchStudentId)}" maxlength="64" aria-describedby="student-note"><small id="student-note">演示账号 demo-001 / demo-002，可切换买家和卖家</small></label>
    </section>
    <nav aria-label="校园服务">${tabs.map(([id, name, symbol]) =>
      `<button type="button" data-tab="${id}" aria-controls="${id}"><span aria-hidden="true">${symbol}</span>${name}</button>`,
    ).join('')}</nav>
    <section class="panel" id="chat">
      <section class="home-review" aria-labelledby="home-review-heading">
        <div class="subheading"><h2 id="home-review-heading">近期复习安排</h2><button type="button" class="secondary" data-open-study-sessions>查看复习安排</button></div>
        <div id="today-review-list" class="today-review-list" aria-live="polite"></div>
      </section>
      <div class="home-review"><div id="today-study-sessions" aria-live="polite"></div></div>
      <section class="home-coursework" id="home-coursework" aria-label="课程作业截止事项"></section>
      <section class="home-exams" id="home-exams" aria-label="最近考试"></section>
      <section id="home-grade-plans" class="home-grade-plans" aria-label="课程成绩目标"></section>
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
      <h2>课表空档与自习计划</h2>
      <div class="planner-toolbar">
        <label ${isOffline ? 'hidden' : ''}>查看范围<select id="study-gap-range"><option value="week">本周</option><option value="day">当天</option></select></label>
        <label><span id="study-gap-date-label">${isOffline ? '选择周起始日期' : '选择周内日期'}</span><input id="week-start" type="date" required></label>
      </div>
      <section id="study-gap-online" ${isOffline ? 'hidden' : ''}>
        <p class="planner-intro">课程来自个人课表，选择空档即可填写自习任务。保存后可编辑或删除，系统会提示课程和计划冲突。</p>
        <div class="planner-toolbar" aria-label="导出自习计划日历">
          <label>导出开始日期<input id="study-gap-calendar-start" type="date" value="${today}" required></label>
          <label>导出结束日期<input id="study-gap-calendar-end" type="date" value="${dateInWeek(today, 6)}" required></label>
          <button type="button" id="study-gap-calendar-download">导出自习计划日历 (.ics)</button>
        </div>
        <p class="planner-intro" id="study-gap-calendar-timezone">自习计划的日期和时间按浏览器时区 ${text(Intl.DateTimeFormat().resolvedOptions().timeZone)} 导出。</p>
        <div id="study-gap-calendar-status" role="status" aria-live="polite"></div>
        <div class="planner-toolbar study-gap-copy-toolbar" aria-label="复制自习计划">
          <button type="button" class="secondary" id="study-gap-copy-open">复制到下一周</button>
        </div>
        <section id="study-gap-copy-preview" class="study-gap-copy-preview" hidden aria-labelledby="study-gap-copy-heading">
          <h3 id="study-gap-copy-heading">复制到下一周</h3>
          <p id="study-gap-copy-summary"></p>
          <div id="study-gap-copy-items" aria-live="polite"></div>
          <div class="study-gap-copy-actions">
            <button type="button" id="study-gap-copy-save">统一保存</button>
            <button type="button" class="secondary" id="study-gap-copy-cancel">取消</button>
          </div>
          <div id="study-gap-copy-status" role="status" aria-live="polite"></div>
        </section>
        <div id="study-gap-status" role="status" aria-live="polite"></div>
        <div id="study-session-conflict" role="status" aria-live="polite"></div>
        <div id="study-gap-days" class="study-gap-days" aria-label="课程、空档和自习计划" aria-live="polite"></div>
        <form id="study-session-form" class="fields study-session-form">
          <h3 class="wide" id="study-session-heading">安排自习</h3>
          <label>任务<input name="task" maxlength="120" required placeholder="例如：完成算法习题"></label>
          <label>日期<input name="date" type="date" required></label>
          <label>开始时间<input name="start" type="time" required></label>
          <label>结束时间<input name="end" type="time" required></label>
          <div class="study-session-form-actions wide">
            <button id="study-session-submit">保存计划</button>
            <button type="button" class="secondary" id="study-session-cancel" hidden>取消编辑</button>
          </div>
        </form>
      </section>
      <section id="study-gap-offline" ${isOffline ? '' : 'hidden'}>
        <p class="planner-intro">导入或手动整理每周课程，在空档中安排自习。课表保存在此浏览器中。</p>
        <form id="planner-import" class="planner-import">
          <label>课程 CSV 文件<input type="file" name="timetable" accept=".csv,text/csv" required></label>
          <button>导入课表</button>
        </form>
        <div id="planner-status" role="status"></div>
        <div id="overlap-warning" role="status"></div>
        <button type="button" class="secondary" id="export-calendar">导出本周日历 (.ics)</button>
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
    </section>
    <section class="panel" id="study-sessions" hidden>
      <h2>复习安排</h2>
      <p class="planner-intro">把课程、作业和考试拆成每天可完成的复习任务，按日期查看并勾选进度。</p>
      <div id="study-sessions-app"></div>
    </section>
    <section class="panel" id="exam-review" hidden>
      <h2>考试复习计划</h2>
      <p class="planner-intro">选择个人课程，填写考试日期、复习章节和每周可用时间。计划独立保存，可随时调整未完成任务。</p>
      <div id="exam-review-app"></div>
    </section>
    <section class="panel" id="exam-itinerary" hidden>
      <div id="exam-itinerary-app"></div>
    </section>
    <section class="panel" id="coursework" hidden>
      <div id="coursework-app"></div>
    </section>
    <section class="panel" id="course-files" hidden>
      <div id="course-files-app"></div>
    </section>
    <section class="panel" id="course-notes" hidden>
      <div id="course-notes-app"></div>
    </section>
    <section class="panel" id="grade-planner" hidden>
      <div id="grade-planner-app"></div>
    </section>
    <section class="panel" id="assignments" hidden>
      <h2>综合事项日程</h2>
      <p class="planner-intro">此工具用于拆分个人事项和导出日历。课程作业截止请在“课程作业”中管理，考试复习请在“考试复习”中管理。</p>
      <div id="assignment-editor">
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
            <button type="button" class="secondary" id="export-assignment-calendar">核对并导出已选择事项 (.ics)</button>
          </div>
        </div>
        <p class="agenda-hint">勾选要导出的截止事项。日程会包含对应的截止时间。</p>
        <div id="assignment-list" class="results"></div>
      </div>
      <section id="assignment-calendar-review" class="assignment-review" aria-labelledby="assignment-calendar-review-title" hidden>
        <h3 id="assignment-calendar-review-title">导出前核对日历</h3>
        <p id="assignment-calendar-review-summary" class="assignment-review-summary"></p>
        <p class="assignment-review-timezone">浏览器时区：<strong id="assignment-calendar-timezone"></strong></p>
        <div id="assignment-calendar-review-items" class="assignment-review-list"></div>
        <div id="assignment-calendar-review-warning" class="assignment-review-warning" role="alert" hidden></div>
        <div class="assignment-review-actions">
          <button type="button" class="secondary" id="assignment-calendar-return">返回调整</button>
          <button type="button" class="secondary" id="assignment-calendar-cancel">取消导出</button>
          <button type="button" id="assignment-calendar-download">下载日历 (.ics)</button>
        </div>
        <div id="assignment-calendar-download-status" role="status" aria-live="polite"></div>
        <div id="assignment-calendar-import-help" class="assignment-calendar-import-help" hidden>
          <h4>导入日历</h4>
          <p><strong>iPhone / iPad：</strong>下载后打开 .ics 文件，按系统提示添加日历事项；入口可能因系统版本而异。</p>
          <p><strong>Google 日历：</strong>在网页端打开“设置”→“导入和导出”，选择此 .ics 文件和目标日历后导入。</p>
          <p>导出前显示的时区是此浏览器的时区。导入后请核对目标日历时区和截止时间显示；此流程未在手机上验证。</p>
        </div>
      </section>
    </section>
    <section class="panel" id="class-calendar" hidden>
      <section class="calendar-review-link" aria-label="复习任务日历入口">
        <div><h2>按日期查看复习任务</h2><p>在复习安排中选择日期，查看当天任务并勾选完成。</p></div>
        <button type="button" data-open-study-sessions>打开复习安排</button>
      </section>
      <div id="class-calendar-app"></div>
    </section>
    <section class="panel" id="classrooms" hidden>
      <h2>空闲教室</h2>
      <p>选择日期和自习时段，系统会排除与本人课程冲突的时间，并按校区、类型、教学楼和最低容量筛选。</p>
      <form id="classroom-form" class="fields">
        <label>校区<select name="campus"><option value="">全部校区</option><option>星轨校区</option><option>晨光校区</option></select></label>
        <label>教室类型<select name="room_type"><option value="">全部类型</option><option>普通教室</option><option>阶梯教室</option></select></label>
        <label>教学楼<select name="building"><option value="">全部教学楼</option><option>星轨教学楼</option><option>晨光教学楼</option></select></label>
        <label>最低容量（人）<input name="min_capacity" type="number" min="1" max="1000" step="1" inputmode="numeric" placeholder="不限"></label>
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
    <section class="panel" id="campus-events" hidden>
      <div id="campus-events-app"></div>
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
const student = () => find<HTMLInputElement>('student').value.trim() || 'demo-001'
const classTimetable = mountClassTimetable(
  find('class-calendar'),
  (course) => void show('course-files', course),
  (course) => void show('course-notes', course),
  (course) => void show('grade-planner', course),
)
const gradePlanner = mountGradePlanner(
  find('grade-planner-app'), student, (course) => void show('grade-planner', course),
  (course) => {
    const url = new URL(location.href)
    if (course) url.searchParams.set('course', course)
    else url.searchParams.delete('course')
    history.replaceState(null, '', url)
  },
)
const studySessions = mountStudySessions(find('study-sessions-app'), find('today-study-sessions'), student)
const courseNotes = mountCourseNotes(find('course-notes-app'), student, (course) => void show('class-calendar', course))
const coursework = mountCourseworkDeadlines(find('home-coursework'), find('coursework-app'), student, () => void show('coursework'))
const courseFiles = mountCourseFiles(find('course-files-app'), student)
const examItinerary = mountExamItinerary(
  find('home-exams'), find('exam-itinerary-app'), student,
  () => void show('exam-itinerary'), (section, course) => void show(section, course),
)
const examReview = mountExamStudyPlanner(
  find('exam-review-app'), find('today-review-list'), student, examItinerary.setReviewPlans,
)
const lostFound = mountLostFound(find('lost-app'), student)
const campusEvents = mountCampusEvents(find('campus-events-app'), student)
const values = (form: HTMLFormElement): Fields => Object.fromEntries(
  Array.from(new FormData(form), ([name, value]) => {
    const input = String(value).trim()
    return [name, !input ? undefined : ['weekday', 'capacity', 'min_capacity'].includes(name) ? Number(input) : input]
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
    title = row.name ?? row.room ?? row.classroom ?? row.room_id ?? row.id
    const location = row.location ?? [row.campus, row.building].filter(Boolean).join(' · ')
    const availableFrom = row.available_from ?? row.start
    const availableUntil = row.available_until ?? row.end
    detail = [location, row.room_type, row.capacity !== undefined ? `容量 ${row.capacity} 人` : undefined,
      row.available_date ?? row.date, availableFrom && availableUntil ? `可用 ${availableFrom}–${availableUntil}` : undefined]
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
let studyGapDays: StudyGapDay[] = []
let studyGapPlans: StudyGapPlan[] = []
let editingStudyPlanId: number | null = null
let studyGapRequest = 0
let studyGapCalendarRequest = 0
let studyGapRange: 'day' | 'week' = 'week'

interface StudyGapCopyItem {
  sourceId: number
  task: string
  date: string
  start: string
  end: string
}

let studyGapCopyItems: StudyGapCopyItem[] = []
let studyGapCopySourceStart = ''
let studyGapCopyTargetStart = ''
let studyGapCopyRequest = 0

function dateInWeek(weekStart: string, offset: number): string {
  const [year, month, day] = weekStart.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + offset)).toISOString().slice(0, 10)
}

function isValidCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(`${value}T00:00:00Z`)
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value
}

function conflictText(conflict: StudyGapConflict): string {
  return `与${conflict.kind}“${conflict.title}”冲突（${conflict.start}–${conflict.end}）`
}

function renderStudyGapConflicts() {
  const conflicts = studyGapDays.flatMap((day) => day.plans.flatMap((plan) =>
    (plan.conflicts ?? []).map((conflict) => ({ plan, conflict })),
  ))
  const container = find('study-session-conflict')
  if (!conflicts.length) {
    container.replaceChildren()
    return
  }
  container.innerHTML = `<div class="study-gap-conflict-notice"><strong>发现日程冲突</strong><ul>${conflicts.map(({ plan, conflict }) =>
    `<li>${text(plan.task)}（${text(plan.date)} ${text(plan.start)}–${text(plan.end)}）：${text(conflictText(conflict))}</li>`,
  ).join('')}</ul></div>`
}

function renderStudyGapDays() {
  const container = find('study-gap-days')
  container.innerHTML = studyGapDays.map((day) => {
    const classes = day.classes.length ? day.classes.map((meeting) => `<article class="study-gap-event study-gap-course">
      <time>${text(meeting.start)}–${text(meeting.end)}</time><strong>${text(meeting.course)}</strong>${meeting.room ? `<small>${text(meeting.room)}</small>` : ''}
    </article>`).join('') : '<p class="study-gap-empty">当天没有课程</p>'
    const freeSlots = day.free_slots.length ? day.free_slots.map((slot) => `<article class="study-gap-free-slot">
      <div><strong>${text(slot.start)}–${text(slot.end)}</strong><small>${slot.duration_minutes} 分钟空档</small></div>
      <button type="button" class="secondary" data-add-free-slot="${text(slot.date)}" data-start="${text(slot.start)}" data-end="${text(slot.end)}">安排自习</button>
    </article>`).join('') : '<p class="study-gap-empty">没有 30 分钟以上的空档</p>'
    const plans = day.plans.length ? day.plans.map((plan) => {
      const conflicts = plan.conflicts ?? []
      return `<article class="study-gap-event study-gap-plan${conflicts.length ? ' has-conflict' : ''}" data-study-session="${text(plan.id)}">
      <time>${text(plan.start)}–${text(plan.end)}</time><strong>${text(plan.task)}</strong>
      ${conflicts.length ? `<small class="study-gap-inline-conflict">${conflicts.map((conflict) => text(conflictText(conflict))).join('；')}</small>` : ''}
      <div class="study-gap-plan-actions"><button type="button" class="secondary" data-edit-study-session="${text(plan.id)}">编辑</button><button type="button" class="secondary" data-delete-study-session="${text(plan.id)}">删除</button></div>
    </article>`
    }).join('') : '<p class="study-gap-empty">尚未安排自习</p>'
    return `<section class="study-gap-day" data-study-date="${text(day.date)}">
      <h3><span>${text(dayOptionsText[new Date(`${day.date}T12:00:00`).getDay() === 0 ? 6 : new Date(`${day.date}T12:00:00`).getDay() - 1])}</span><time datetime="${text(day.date)}">${text(day.date.slice(5))}</time></h3>
      <div class="study-gap-day-section"><h4>课程</h4>${classes}</div>
      <div class="study-gap-day-section"><h4>空档</h4>${freeSlots}</div>
      <div class="study-gap-day-section"><h4>自习计划</h4>${plans}</div>
    </section>`
  }).join('')
  renderStudyGapConflicts()
}

async function loadStudyGapPlans(successMessage?: string) {
  const requestId = ++studyGapRequest
  const owner = student()
  const selectedDate = find<HTMLInputElement>('week-start').value
  if (!selectedDate) return
  const startDate = studyGapRange === 'week' ? mondayOf(selectedDate) : selectedDate
  const endDate = studyGapRange === 'week' ? dateInWeek(startDate, 6) : startDate
  status('study-gap-status', studyGapRange === 'week' ? '正在读取本周课表和自习计划…' : '正在读取当天课表和自习计划…')
  try {
    const result = await listStudyGapPlans(owner, startDate, endDate)
    if (requestId !== studyGapRequest || owner !== student()) return
    studyGapDays = result.days
    studyGapPlans = result.items
    renderStudyGapDays()
    if (successMessage) status('study-gap-status', successMessage)
    else find('study-gap-status').replaceChildren()
  } catch (error) {
    if (requestId !== studyGapRequest || owner !== student()) return
    studyGapDays = []
    studyGapPlans = []
    find('study-gap-days').replaceChildren()
    find('study-session-conflict').replaceChildren()
    status('study-gap-status', error instanceof Error ? error.message : '课表空档加载失败，请稍后重试。', true)
  }
}

function resetStudyGapCopyPreview() {
  studyGapCopyRequest += 1
  studyGapCopyItems = []
  studyGapCopySourceStart = ''
  studyGapCopyTargetStart = ''
  find('study-gap-copy-preview').hidden = true
  find('study-gap-copy-summary').replaceChildren()
  find('study-gap-copy-items').replaceChildren()
  find('study-gap-copy-status').replaceChildren()
  find<HTMLButtonElement>('study-gap-copy-save').disabled = false
}

function renderStudyGapCopyPreview() {
  const sourceEnd = dateInWeek(studyGapCopySourceStart, 6)
  const targetEnd = dateInWeek(studyGapCopyTargetStart, 6)
  const summary = find('study-gap-copy-summary')
  summary.textContent = `源周 ${studyGapCopySourceStart} 至 ${sourceEnd}，目标周 ${studyGapCopyTargetStart} 至 ${targetEnd}。共 ${studyGapCopyItems.length} 条自习计划，默认全部勾选。`
  const items = find('study-gap-copy-items')
  if (!studyGapCopyItems.length) {
    items.innerHTML = '<p class="study-gap-empty">本周没有可复制的自习计划。</p>'
  } else {
    items.innerHTML = studyGapCopyItems.map((plan) => `<article class="study-gap-copy-item" data-copy-plan="${text(plan.sourceId)}" data-copy-plan-id="${text(plan.sourceId)}">
      <label><input type="checkbox" data-copy-select checked> 复制这条安排</label>
      <div class="study-gap-copy-item-fields">
        <label>任务<input type="text" maxlength="120" data-copy-field="task" data-copy-task value="${text(plan.task)}"></label>
        <label>日期<input type="date" data-copy-field="date" data-copy-date value="${text(plan.date)}" required></label>
        <label>开始时间<input type="time" data-copy-field="start" data-copy-start value="${text(plan.start)}" required></label>
        <label>结束时间<input type="time" data-copy-field="end" data-copy-end value="${text(plan.end)}" required></label>
      </div>
    </article>`).join('')
  }
  find<HTMLButtonElement>('study-gap-copy-save').disabled = !studyGapCopyItems.length
}

function readSelectedStudyGapCopyItems(): StudyGapCopyItem[] {
  return Array.from(find('study-gap-copy-items').querySelectorAll<HTMLElement>('[data-copy-plan]'))
    .filter((row) => row.querySelector<HTMLInputElement>('[data-copy-select]')?.checked)
    .map((row) => ({
      sourceId: Number(row.dataset.copyPlanId),
      task: row.querySelector<HTMLInputElement>('[data-copy-field="task"]')?.value.trim() ?? '',
      date: row.querySelector<HTMLInputElement>('[data-copy-field="date"]')?.value ?? '',
      start: row.querySelector<HTMLInputElement>('[data-copy-field="start"]')?.value ?? '',
      end: row.querySelector<HTMLInputElement>('[data-copy-field="end"]')?.value ?? '',
    }))
}

async function reloadStudyGapAfterCopy(owner: string, sourceStart: string, targetStart: string) {
  const sourceEnd = dateInWeek(sourceStart, 6)
  const targetEnd = dateInWeek(targetStart, 6)
  const sourceResult = await listStudyGapPlans(owner, sourceStart, sourceEnd)
  const targetResult = await listStudyGapPlans(owner, targetStart, targetEnd)
  const selectedDate = find<HTMLInputElement>('week-start').value
  const currentStart = studyGapRange === 'week' ? mondayOf(selectedDate) : selectedDate
  const currentEnd = studyGapRange === 'week' ? dateInWeek(currentStart, 6) : currentStart
  const currentResult = currentStart === sourceStart && currentEnd === sourceEnd
    ? sourceResult
    : await listStudyGapPlans(owner, currentStart, currentEnd)
  if (owner !== student()) return
  studyGapDays = currentResult.days
  studyGapPlans = currentResult.items
  renderStudyGapDays()
  // Keep the target response available for the caller's refresh guarantee, even when it
  // is outside the currently displayed week.
  void targetResult
}

find<HTMLButtonElement>('study-gap-calendar-download').addEventListener('click', async (event) => {
  const button = event.currentTarget as HTMLButtonElement
  const startDate = find<HTMLInputElement>('study-gap-calendar-start').value
  const endDate = find<HTMLInputElement>('study-gap-calendar-end').value
  if (!isValidCalendarDate(startDate) || !isValidCalendarDate(endDate)) {
    status('study-gap-calendar-status', '请选择有效的开始和结束日期。', true)
    return
  }
  if (startDate > endDate) {
    status('study-gap-calendar-status', '结束日期不能早于开始日期。', true)
    return
  }

  const requestId = ++studyGapCalendarRequest
  const owner = student()
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone
  find('study-gap-calendar-timezone').textContent = `自习计划的日期和时间按浏览器时区 ${timeZone} 导出。`
  button.disabled = true
  status('study-gap-calendar-status', '正在读取所选日期范围内的自习计划…')
  try {
    const { items } = await listStudyGapPlans(owner, startDate, endDate)
    if (requestId !== studyGapCalendarRequest || owner !== student()) return
    if (find<HTMLInputElement>('study-gap-calendar-start').value !== startDate
      || find<HTMLInputElement>('study-gap-calendar-end').value !== endDate) {
      status('study-gap-calendar-status', '日期范围已更改，请重新导出。', true)
      return
    }
    if (!items.length) {
      status('study-gap-calendar-status', '所选日期范围内没有自习计划，未生成日历文件。')
      return
    }

    const calendar = exportStudyGapPlansCalendar(items, timeZone)
    const downloadUrl = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = downloadUrl
    link.download = `study-plans-${startDate}-${endDate}.ics`
    link.hidden = true
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 0)
    status(
      'study-gap-calendar-status',
      `已导出 ${items.length} 条自习计划，时区为 ${timeZone}。这是一次性快照，后续安排不会自动同步，日历客户端去重或更新不作保证。`,
    )
  } catch (error) {
    if (requestId !== studyGapCalendarRequest || owner !== student()) return
    status('study-gap-calendar-status', error instanceof Error ? error.message : '自习计划日历导出失败，请稍后重试。', true)
  } finally {
    if (requestId === studyGapCalendarRequest) button.disabled = false
  }
})

find<HTMLButtonElement>('study-gap-copy-open').addEventListener('click', async (event) => {
  const button = event.currentTarget as HTMLButtonElement
  const selectedDate = find<HTMLInputElement>('week-start').value
  if (!selectedDate) {
    find('study-gap-copy-preview').hidden = false
    status('study-gap-copy-status', '请先选择要复制的周。', true)
    return
  }

  const sourceStart = mondayOf(selectedDate)
  const sourceEnd = dateInWeek(sourceStart, 6)
  const targetStart = dateInWeek(sourceStart, 7)
  const owner = student()
  const requestId = ++studyGapCopyRequest
  studyGapCopySourceStart = sourceStart
  studyGapCopyTargetStart = targetStart
  studyGapCopyItems = []
  find('study-gap-copy-preview').hidden = false
  find('study-gap-copy-summary').textContent = `正在读取 ${sourceStart} 至 ${sourceEnd} 的自习计划…`
  find('study-gap-copy-items').replaceChildren()
  find<HTMLButtonElement>('study-gap-copy-save').disabled = true
  status('study-gap-copy-status', '正在读取本周自习计划…')
  button.disabled = true
  try {
    const result = await listStudyGapPlans(owner, sourceStart, sourceEnd)
    if (requestId !== studyGapCopyRequest || owner !== student()) return
    studyGapCopyItems = result.items.map((plan) => ({
      sourceId: plan.id,
      task: plan.task,
      date: dateInWeek(plan.date, 7),
      start: plan.start,
      end: plan.end,
    }))
    renderStudyGapCopyPreview()
    find('study-gap-copy-status').replaceChildren()
    if (!studyGapCopyItems.length) status('study-gap-copy-status', '本周没有可复制的自习计划。')
  } catch (error) {
    if (requestId !== studyGapCopyRequest || owner !== student()) return
    renderStudyGapCopyPreview()
    status('study-gap-copy-status', error instanceof Error ? error.message : '读取自习计划失败，请稍后重试。', true)
  } finally {
    if (requestId === studyGapCopyRequest) button.disabled = false
  }
})

find<HTMLButtonElement>('study-gap-copy-save').addEventListener('click', async (event) => {
  const button = event.currentTarget as HTMLButtonElement
  const selectedItems = readSelectedStudyGapCopyItems()
  if (!selectedItems.length) {
    status('study-gap-copy-status', '请至少选择一条自习计划。', true)
    return
  }
  if (selectedItems.some((item) => !item.task || !isValidCalendarDate(item.date)
    || !validTime(item.start) || !validTime(item.end) || item.start >= item.end)) {
    status('study-gap-copy-status', '请检查复制条目的任务、日期和时间。', true)
    return
  }
  if (!studyGapCopySourceStart || !studyGapCopyTargetStart) {
    status('study-gap-copy-status', '复制日期已失效，请重新打开预览。', true)
    return
  }

  const owner = student()
  const sourceStart = studyGapCopySourceStart
  const targetStart = studyGapCopyTargetStart
  let saved = 0
  button.disabled = true
  find<HTMLButtonElement>('study-gap-copy-cancel').disabled = true
  status('study-gap-copy-status', `正在保存 ${selectedItems.length} 条自习计划…`)
  try {
    for (const item of selectedItems) {
      await createStudyGapPlan({
        student_id: owner,
        task: item.task,
        date: item.date,
        start: item.start,
        end: item.end,
      })
      saved += 1
    }
    await reloadStudyGapAfterCopy(owner, sourceStart, targetStart)
    resetStudyGapCopyPreview()
    status('study-gap-status', `已复制 ${saved} 条自习计划到下一周。`)
  } catch (error) {
    const message = error instanceof Error ? error.message : '保存复制计划失败，请稍后重试。'
    status('study-gap-copy-status', `${saved ? `已保存 ${saved} 条，` : ''}${message}`, true)
  } finally {
    button.disabled = false
    find<HTMLButtonElement>('study-gap-copy-cancel').disabled = false
  }
})

find<HTMLButtonElement>('study-gap-copy-cancel').addEventListener('click', () => {
  resetStudyGapCopyPreview()
})

function resetStudySessionForm() {
  const element = find<HTMLFormElement>('study-session-form')
  element.reset()
  editingStudyPlanId = null
  find('study-session-heading').textContent = '安排自习'
  find<HTMLButtonElement>('study-session-cancel').hidden = true
  find<HTMLButtonElement>('study-session-submit').textContent = '保存计划'
}

function editStudySession(plan: StudyGapPlan) {
  const element = find<HTMLFormElement>('study-session-form')
  const fields = new FormData(element)
  fields.set('task', plan.task)
  fields.set('date', plan.date)
  fields.set('start', plan.start)
  fields.set('end', plan.end)
  for (const [name, value] of fields) {
    const input = element.elements.namedItem(name)
    if (input instanceof HTMLInputElement) input.value = String(value)
  }
  editingStudyPlanId = plan.id
  find('study-session-heading').textContent = '编辑自习计划'
  find<HTMLButtonElement>('study-session-submit').textContent = '保存修改'
  find<HTMLButtonElement>('study-session-cancel').hidden = false
  find<HTMLFormElement>('study-session-form').scrollIntoView({ behavior: 'smooth', block: 'nearest' })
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

find<HTMLSelectElement>('study-gap-range').addEventListener('change', (event) => {
  studyGapRange = (event.target as HTMLSelectElement).value as 'day' | 'week'
  const selectedDate = find<HTMLInputElement>('week-start').value
  find('study-gap-date-label').textContent = studyGapRange === 'week' ? '选择周内日期' : '选择日期'
  if (studyGapRange === 'week' && selectedDate) {
    find<HTMLInputElement>('week-start').value = mondayOf(selectedDate)
  }
  if (!isOffline) void loadStudyGapPlans()
})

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
  const selectedDate = weekInput.value
  weekInput.value = selectedDate && !isOffline && studyGapRange === 'day'
    ? selectedDate
    : mondayOf(selectedDate || today)
  refreshPlanner()
  if (!isOffline) void loadStudyGapPlans()
})

form('study-session-form', 'study-gap-status', async (element) => {
  const fields = new FormData(element)
  const plan = {
    student_id: student(),
    task: String(fields.get('task') ?? '').trim(),
    date: String(fields.get('date') ?? ''),
    start: String(fields.get('start') ?? ''),
    end: String(fields.get('end') ?? ''),
  }
  const result = editingStudyPlanId === null
    ? await createStudyGapPlan(plan)
    : await updateStudyGapPlan(editingStudyPlanId, plan)
  resetStudySessionForm()
  const message = result.conflicts.length
    ? '计划已保存，请查看下方冲突提示并调整时间。'
    : '计划已保存。'
  await loadStudyGapPlans(message)
})

find('study-gap-days').addEventListener('click', async (event) => {
  const target = event.target as HTMLElement
  const addButton = target.closest<HTMLButtonElement>('[data-add-free-slot]')
  if (addButton) {
    resetStudySessionForm()
    const formElement = find<HTMLFormElement>('study-session-form')
    const dateField = formElement.elements.namedItem('date') as HTMLInputElement
    const startField = formElement.elements.namedItem('start') as HTMLInputElement
    const endField = formElement.elements.namedItem('end') as HTMLInputElement
    const taskField = formElement.elements.namedItem('task') as HTMLInputElement
    dateField.value = addButton.dataset.addFreeSlot!
    startField.value = addButton.dataset.start!
    endField.value = addButton.dataset.end!
    taskField.focus()
    return
  }
  const editButton = target.closest<HTMLButtonElement>('[data-edit-study-session]')
  if (editButton) {
    const plan = studyGapPlans.find((item) => item.id === Number(editButton.dataset.editStudySession))
    if (plan) editStudySession(plan)
    return
  }
  const deleteButton = target.closest<HTMLButtonElement>('[data-delete-study-session]')
  if (!deleteButton) return
  deleteButton.disabled = true
  const id = Number(deleteButton.dataset.deleteStudySession)
  try {
    await deleteStudyGapPlan(id, student())
    if (editingStudyPlanId === id) resetStudySessionForm()
    await loadStudyGapPlans('自习计划已删除。')
  } catch (error) {
    status('study-gap-status', error instanceof Error ? error.message : '删除计划失败，请稍后重试。', true)
  } finally {
    deleteButton.disabled = false
  }
})

find('study-session-cancel').addEventListener('click', resetStudySessionForm)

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
    const dueText = assignment.dueAt && validDateTime(assignment.dueAt)
      ? `${assignment.dueAt.replace('T', ' ')}（具体时刻）`
      : validDate(assignment.deadline) ? `${assignment.deadline}（全天）` : '未填写截止日期'
    const steps = assignment.steps ?? []
    const overdue = assignmentOverdue(assignment)
    const selected = selectedAssignmentIds.has(assignment.id) ? 'checked' : ''
    return `<article class="result assignment-card ${overdue ? 'is-overdue' : ''} ${assignment.completed ? 'is-completed' : ''}" data-assignment="${text(assignment.id)}" data-course-id="${text(assignment.courseId ?? '')}">
      <div class="assignment-card-head">
        <label class="assignment-export"><input type="checkbox" data-export-assignment="${text(assignment.id)}" ${selected} aria-label="导出${text(assignment.title)}截止事项"></label>
        <div class="assignment-card-title"><span class="assignment-kind">${assignment.kind === 'exam' ? '考试' : '作业'}</span><h3>${text(assignment.title)}</h3><p>${text(assignment.course || '未关联课程')} · <time>${text(dueText)}</time> · 预计 ${text(assignment.estimatedMinutes)} 分钟</p></div>
        ${overdue ? '<strong class="assignment-status overdue-label">已逾期</strong>' : assignment.completed ? '<strong class="assignment-status done-label">已完成</strong>' : ''}
      </div>
      <div class="assignment-card-controls"><label>优先级<select data-assignment-field="priority" aria-label="${text(assignment.title)}优先级">${[1, 2, 3, 4, 5].map((value) => `<option value="${value}" ${value === (assignment.priority ?? 3) ? 'selected' : ''}>${value}${value === 5 ? ' · 最高' : value === 1 ? ' · 较低' : ''}</option>`).join('')}</select></label>
        <div class="assignment-card-actions"><button type="button" class="secondary" data-assignment-calendar="${text(assignment.id)}">核对并导出此项日历</button><button type="button" class="secondary" data-assignment-complete="${text(assignment.id)}">${assignment.completed ? '恢复为未完成' : '标记完成'}</button></div></div>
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
  selectedAssignmentIds.add(assignmentPlanner.assignments.at(-1)!.id)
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
  selectedAssignmentIds = new Set(assignments.filter((item) => !item.completed).map((item) => item.id))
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
  else if (target.matches('[data-export-assignment]')) {
    if ((target as HTMLInputElement).checked) selectedAssignmentIds.add(assignment.id)
    else selectedAssignmentIds.delete(assignment.id)
    return
  }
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
  const target = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-assignment-calendar], [data-assignment-complete], [data-step-add], [data-step-remove]')
  if (!target) return
  if (target.dataset.assignmentCalendar) {
    openAssignmentCalendarReview([target.dataset.assignmentCalendar])
    return
  }
  const row = target.closest<HTMLElement>('[data-assignment]')
  const assignment = assignmentPlanner.assignments.find((item) => item.id === row?.dataset.assignment)
  if (!assignment) return
  if (target.dataset.assignmentComplete) assignment.completed = !assignment.completed
  else if (target.dataset.stepAdd) assignment.steps = [...(assignment.steps ?? []), { id: newAssignmentStepId(), text: '', completed: false }]
  else if (target.dataset.stepRemove) assignment.steps = (assignment.steps ?? []).filter((step) => step.id !== target.dataset.stepRemove)
  saveAssignmentPlanner()
  renderAssignmentPlanner()
})

function openAssignmentCalendarReview(ids: Iterable<string>) {
  selectedAssignmentIds = new Set(ids)
  const selectedAssignments = assignmentPlanner.assignments.filter((item) => selectedAssignmentIds.has(item.id))
  if (!selectedAssignments.length) {
    status('assignment-status', '请先选择要核对的截止事项。', true)
    return
  }
  renderAssignmentPlanner()
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || '未知'
  const reviewItems = find('assignment-calendar-review-items')
  const validAssignments = selectedAssignments.filter((item) => validDate(item.deadline) && (!item.dueAt || validDateTime(item.dueAt)))
  const invalidAssignments = selectedAssignments.filter((item) => !validDate(item.deadline) || Boolean(item.dueAt && !validDateTime(item.dueAt)))
  find('assignment-calendar-review-summary').textContent = `已选择 ${selectedAssignments.length} 项，其中 ${validAssignments.length} 项可导出。`
  find('assignment-calendar-timezone').textContent = timezone
  reviewItems.innerHTML = `<ul>${selectedAssignments.map((item) => {
    const isValid = validDate(item.deadline) && (!item.dueAt || validDateTime(item.dueAt))
    const due = item.dueAt && validDateTime(item.dueAt)
      ? `${item.dueAt.replace('T', ' ')}（浏览器本地时间）`
      : validDate(item.deadline) ? `${item.deadline}（全天）` : item.deadline || '未填写截止日期'
    return `<li class="${isValid ? '' : 'is-invalid'}"><strong>${text(item.title)}</strong><span>${text(item.course || '未关联课程')}</span><time>${text(due)}</time>${isValid ? '' : '<em>无法导出：请检查截止日期或时间</em>'}</li>`
  }).join('')}</ul>`
  const warning = find('assignment-calendar-review-warning')
  warning.hidden = invalidAssignments.length === 0
  warning.textContent = invalidAssignments.length
    ? `以下 ${invalidAssignments.length} 项缺少有效截止日期或时间，已列出并阻止下载。请返回取消勾选这些事项，或调整截止日期后重新核对。`
    : ''
  find<HTMLButtonElement>('assignment-calendar-download').disabled = invalidAssignments.length > 0 || validAssignments.length === 0
  find('assignment-calendar-download-status').replaceChildren()
  find('assignment-calendar-import-help').hidden = true
  find('assignment-editor').hidden = true
  find('assignment-calendar-review').hidden = false
  find<HTMLButtonElement>('assignment-calendar-return').focus()
}

function closeAssignmentCalendarReview(message?: string) {
  find('assignment-calendar-review').hidden = true
  find('assignment-editor').hidden = false
  if (message) status('assignment-status', message)
  const selected = find('assignment-list').querySelector<HTMLInputElement>('[data-export-assignment]:checked')
  ;(selected ?? find<HTMLButtonElement>('export-assignment-calendar')).focus()
}

find('export-assignment-calendar').addEventListener('click', () => {
  openAssignmentCalendarReview(selectedAssignmentIds)
})

find('assignment-calendar-return').addEventListener('click', () => closeAssignmentCalendarReview())
find('assignment-calendar-cancel').addEventListener('click', () => closeAssignmentCalendarReview('已取消导出，已保留当前选择。'))
find('assignment-calendar-download').addEventListener('click', () => {
  const selectedIds = [...selectedAssignmentIds]
  const selectedAssignments = assignmentPlanner.assignments.filter((item) => selectedAssignmentIds.has(item.id))
  if (!selectedIds.length) {
    find<HTMLButtonElement>('assignment-calendar-download').disabled = true
    return
  }
  try {
    const calendar = exportDeadlinesCalendar(selectedAssignments, selectedIds)
    const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'coursework-deadlines.ics'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    find('assignment-calendar-download-status').textContent = `已下载 ${selectedIds.length} 个截止事项。请按下方说明导入并核对日历时区。`
    find('assignment-calendar-import-help').hidden = false
  } catch (error) {
    const message = error instanceof Error ? error.message : '日历生成失败，请返回检查事项。'
    find('assignment-calendar-download-status').textContent = message
    find<HTMLButtonElement>('assignment-calendar-download').disabled = true
  }
})

function cards(name: string, rows: Row[] = [], actions = false) {
  return rows.length ? `<div class="results">${rows.map((row) => rowCard(name, row, actions)).join('')}</div>` : '<p class="notice">暂无符合条件的记录。</p>'
}

function renderReply(question: string, reply: ChatReply) {
  const citations = reply.citations.map((citation) =>
    `<article class="citation"><strong>${text(citation.title)} · ${text(citation.article)}</strong><p>${text(citation.text)}</p></article>`,
  ).join('')
  const downloadUrl = typeof reply.data?.download_url === 'string'
    ? courseCalendarDownloadHref(reply.data.download_url)
    : null
  const download = downloadUrl
    ? `<p><a href="${text(downloadUrl)}">${text(reply.data?.filename || '下载课表日历文件')}</a></p>`
    : ''
  const rows = reply.tool && reply.data?.items?.length ? cards(reply.tool, reply.data.items) : ''
  find('conversation').insertAdjacentHTML('beforeend',
    `<div class="exchange"><p class="question">${text(question)}</p><div class="answer"><p>${text(reply.answer)}</p>${download}${citations}${rows}</div></div>`,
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
  const query = { ...values(element), student_id: student() } as {
    student_id: string; date: string; start: string; end: string; campus?: string; room_type?: string; building?: string; min_capacity?: number
  }
  const result = await findAvailableRooms(query)
  if (result.conflicts?.length) {
    const courseNames = result.conflicts.map((item) => item.title).filter(Boolean).join('、')
    status('classroom-results', `你在 ${query.date} ${query.start}–${query.end} 有课程冲突${courseNames ? `：${courseNames}` : ''}，请换一个时段。`)
  } else if (!result.items?.length) {
    status('classroom-results', `在 ${query.date} ${query.start}–${query.end} 没有符合筛选条件的空闲教室。`)
  } else {
    find('classroom-results').innerHTML = cards('find_empty_classrooms', result.items)
  }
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

async function show(section: string, course?: string) {
  for (const [id] of tabs) {
    find(id).hidden = section !== id
    document.querySelector(`[data-tab="${id}"]`)!.setAttribute('aria-pressed', String(section === id))
  }
  const url = new URL(location.href)
  if (section === 'lost') url.searchParams.set('route', 'lost-found')
  else if (section === 'class-calendar') url.searchParams.set('route', 'class-timetable')
  else if (section === 'coursework') url.searchParams.set('route', 'coursework')
  else if (section === 'course-files') url.searchParams.set('route', 'course-files')
  else if (section === 'course-notes') url.searchParams.set('route', 'course-notes')
  else if (section === 'grade-planner') url.searchParams.set('route', 'grade-planner')
  else if (section === 'exam-itinerary') url.searchParams.set('route', 'exam-itinerary')
  else if (section === 'campus-events') url.searchParams.set('route', 'campus-events')
  else if (['lost-found', 'class-timetable', 'coursework', 'course-files', 'course-notes', 'exam-itinerary', 'grade-planner', 'campus-events'].includes(url.searchParams.get('route') ?? '')) url.searchParams.delete('route')
  if (section === 'grade-planner' && course?.trim()) url.searchParams.set('course', course.trim())
  else url.searchParams.delete('course')
  history.replaceState(null, '', url)

  if (section === 'planner' && !isOffline) await loadStudyGapPlans()
  if (section === 'class-calendar') await classTimetable.refresh(course)
  if (section === 'grade-planner') gradePlanner.refresh(course)
  if (section === 'booking') await bookings()
  if (section === 'chat' || section === 'coursework') await coursework.refresh()
  if (section === 'chat') gradePlanner.refreshHome()
  if (section === 'chat' || section === 'study-sessions') await studySessions.refresh()
  if (section === 'course-files') await courseFiles.refresh(course)
  if (section === 'course-notes') await courseNotes.refresh(course)
  if (section === 'chat' || section === 'exam-itinerary') await examItinerary.refresh()
  if (section === 'study-groups') await studyGroups()
  if (section === 'campus-events') await campusEvents.refresh()
  if (section === 'chat' || section === 'exam-review' || section === 'exam-itinerary') await examReview.refresh()
  if (section === 'exam-review') {
    if (course) {
      const courseSelect = find<HTMLSelectElement>('exam-review-app').querySelector<HTMLSelectElement>('select[name="course"]')
      if (courseSelect && Array.from(courseSelect.options).some((option) => option.value === course)) {
        courseSelect.value = course
      }
    }
  }
  if (section === 'assignments') {
    assignmentOwner = student()
    assignmentPlanner.assignments = loadAssignmentPlanner(assignmentOwner).assignments
    selectedAssignmentIds = new Set(assignmentPlanner.assignments.filter((item) => !item.completed).map((item) => item.id))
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
}

document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((button) => {
  button.addEventListener('click', () => void show(button.dataset.tab!))
})
app.addEventListener('click', (event) => {
  const trigger = (event.target as HTMLElement).closest<HTMLElement>('[data-open-study-sessions]')
  if (!trigger) return
  event.preventDefault()
  void show('study-sessions')
})

find('student').addEventListener('change', () => {
  studyGapCalendarRequest += 1
  find<HTMLButtonElement>('study-gap-calendar-download').disabled = false
  find('study-gap-calendar-status').replaceChildren()
  const url = new URL(location.href)
  const hashParams = new URLSearchParams(url.hash.slice(1))
  hashParams.set('student_id', student())
  url.hash = hashParams.toString()
  history.replaceState(null, '', url)

  find('schedule-results').replaceChildren()
  assignmentOwner = student()
  assignmentPlanner.assignments = loadAssignmentPlanner(assignmentOwner).assignments
  selectedAssignmentIds = new Set(assignmentPlanner.assignments.filter((item) => !item.completed).map((item) => item.id))
  renderAssignmentPlanner()
  const active = document.querySelector<HTMLButtonElement>('[data-tab][aria-pressed="true"]')
  if (active?.dataset.tab) void show(active.dataset.tab, new URLSearchParams(location.search).get('course') ?? undefined)
  else {
    void studySessions.refresh()
    void examReview.refresh()
    void coursework.refresh()
  }
})
const initialParams = new URLSearchParams(location.search)
const initialRoute = initialParams.get('route')
void show(
  initialRoute === 'lost-found' ? 'lost'
    : initialRoute === 'class-timetable' ? 'class-calendar'
      : initialRoute === 'grade-planner' ? 'grade-planner'
      : initialRoute === 'study-sessions' ? 'study-sessions'
      : initialRoute === 'coursework' ? 'coursework'
        : initialRoute === 'course-files' ? 'course-files'
        : initialRoute === 'course-notes' ? 'course-notes'
        : initialRoute === 'exam-itinerary' ? 'exam-itinerary'
          : initialRoute === 'campus-events' ? 'campus-events'
          : 'chat',
  initialRoute === 'grade-planner' ? initialParams.get('course') ?? undefined : undefined,
)
