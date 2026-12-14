import {
  addAssignmentFocus, createCoursework, deleteCoursework, exportCourseworkCalendar, removeAssignmentFocus,
  isOffline, listAssignmentFocus, listCoursework, setAssignmentFocusCompletion, setCourseworkCompletion,
  tool, updateCoursework,
} from './api'
import type { AssignmentFocus, AssignmentFocusItem, CourseworkInput, CourseworkItem } from './api'
import { linkedCourseFiles, linkCourseFiles, listCourseFiles, openCourseFile } from './course_file_store'
import type { CourseFileRecord } from './course_file_store'
import { courseworkDateKey, courseworkWeekDateKeys, formatCourseworkWeekDate, offsetCourseworkDateKey } from './coursework_dates'
import './coursework_deadlines.css'

type DueGroup = CourseworkItem['due_group']

const groups: { id: DueGroup; title: string }[] = [
  { id: 'today', title: '今天要交' },
  { id: 'upcoming', title: '未来七天' },
  { id: 'overdue', title: '已逾期' },
  { id: 'later', title: '更晚截止' },
  { id: 'completed', title: '已完成' },
]

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function browserTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'
}

function makeCourseworkStepId(): string {
  return `step-${globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`}`
}

function localDateTime(value: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  const adjusted = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return adjusted.toISOString().slice(0, 16)
}

function currentLocalDateTime(): string {
  const date = new Date()
  date.setMinutes(0, 0, 0)
  date.setHours(date.getHours() + 1)
  return localDateTime(date.toISOString())
}

export function formatCourseworkDeadline(value: string | null): string {
  if (!value) return '未设置截止时间'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit',
  }).format(new Date(value))
}

export function safeSubmitUrl(value: string | null): string {
  if (!value) return ''
  try {
    const url = new URL(value)
    return ['http:', 'https:'].includes(url.protocol) ? url.href : ''
  } catch {
    return ''
  }
}

function feedback(root: HTMLElement, message: string, error = false): void {
  const target = root.querySelector<HTMLElement>('[data-coursework-feedback]')
  if (!target) return
  target.textContent = message
  target.classList.toggle('error', error)
}

async function downloadCalendar(course: string, studentId: string, root: HTMLElement): Promise<void> {
  try {
    const calendar = await exportCourseworkCalendar(studentId, course)
    const url = URL.createObjectURL(calendar)
    const link = document.createElement('a')
    link.href = url
    link.download = 'coursework-deadlines.ics'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    feedback(root, '课程作业日历已下载。')
  } catch (error) {
    feedback(root, error instanceof Error ? error.message : '日历文件无法导出。', true)
  }
}

function linkedFileButtons(files: CourseFileRecord[]): string {
  return files.length
    ? `<div class="coursework-linked-files" aria-label="已关联课程资料">${files.map((file) => `<button type="button" class="secondary" data-course-file-open="${escapeHtml(file.id)}">打开 ${escapeHtml(file.name)}</button>`).join('')}</div>`
    : '<p class="coursework-no-details">尚未关联课程资料</p>'
}

const priorityLabels: Record<CourseworkItem['priority'], string> = { high: '高优先级', medium: '中优先级', low: '低优先级' }

export function courseworkProgressMarkup(item: CourseworkItem, editable = false): string {
  if (!item.steps.length) return ''
  const steps = item.steps.map((step) => editable
    ? `<label class="coursework-step"><input type="checkbox" data-coursework-step="${escapeHtml(item.id)}" data-step-id="${escapeHtml(step.id)}" ${step.completed ? 'checked' : ''}><span>${escapeHtml(step.text)}</span></label>`
    : `<li class="${step.completed ? 'is-completed' : ''}" data-coursework-step="${escapeHtml(item.id)}" data-step-id="${escapeHtml(step.id)}"><span aria-hidden="true">${step.completed ? '✓' : '○'}</span> ${escapeHtml(step.text)}</li>`).join('')
  const list = editable ? `<div class="coursework-steps">${steps}</div>` : `<ul class="coursework-steps coursework-steps-readonly">${steps}</ul>`
  return `<div class="coursework-progress" data-coursework-progress="${escapeHtml(item.id)}"><div class="coursework-progress-heading"><strong>完成进度 ${item.progress}%</strong><span>${item.steps.filter((step) => step.completed).length}/${item.steps.length} 步</span></div><progress max="100" value="${item.progress}" aria-label="${escapeHtml(item.title)}完成进度">${item.progress}%</progress>${list}${editable ? `<form class="coursework-add-step" data-coursework-add-step="${escapeHtml(item.id)}"><label><span>添加步骤</span><input name="step" maxlength="200" required placeholder="例如：整理实验数据"></label><button type="submit" class="secondary">添加</button></form>` : ''}</div>`
}

function itemCard(
  item: CourseworkItem,
  editable: boolean,
  linkedFiles: CourseFileRecord[],
  availableFiles: CourseFileRecord[],
): string {
  const submitUrl = safeSubmitUrl(item.submit_url)
  const completionLabel = item.completed ? '重新打开' : '标记完成'
  const completedNote = item.completed ? '<small class="coursework-completed-note">仅记录为本人已完成</small>' : ''
  const priority = `<span class="coursework-priority priority-${item.priority}">${priorityLabels[item.priority] ?? '中优先级'}</span>`
  const progress = courseworkProgressMarkup(item, editable)
  const notes = item.notes ? `<p class="coursework-notes">${escapeHtml(item.notes)}</p>` : ''
  const submitLink = submitUrl ? `<a class="coursework-submit-link" data-coursework-link href="${escapeHtml(submitUrl)}" target="_blank" rel="noopener noreferrer">打开提交链接 ↗</a>` : ''
  const linkedFilesMarkup = linkedFileButtons(linkedFiles)
  const fileEditor = editable
    ? `<details class="coursework-files-editor" data-coursework-files>
        <summary>关联课程资料（${linkedFiles.length}）</summary>
        ${availableFiles.length
    ? `<fieldset><legend>选择要关联的资料</legend>${availableFiles.map((file) => `<label><input type="checkbox" data-coursework-file-select="${escapeHtml(file.id)}" ${linkedFiles.some((linked) => linked.id === file.id) ? 'checked' : ''}><span>${escapeHtml(file.name)} · ${escapeHtml(file.kind)}${file.note ? ` · ${escapeHtml(file.note)}` : ''}</span></label>`).join('')}</fieldset>
          <button type="button" class="secondary" data-coursework-file-save="${escapeHtml(item.id)}">保存关联</button>
          ${linkedFilesMarkup}`
    : '<p class="coursework-no-details">这门课程还没有资料，请先在“课程资料”中添加。</p>'}
      </details>`
    : linkedFilesMarkup
  const details = editable
    ? `${notes}${submitLink}${fileEditor}`
    : `<details class="coursework-card-details" data-coursework-home-details>
        <summary data-coursework-home-detail>查看作业详情</summary>
        <div class="coursework-card-details-content">${notes || '<p class="coursework-no-details">暂无备注</p>'}${submitLink || '<p class="coursework-no-details">未填写提交链接</p>'}${linkedFilesMarkup}</div>
      </details>`
  return `<article class="coursework-card${item.due_group === 'overdue' ? ' is-overdue' : ''}${item.completed ? ' is-completed' : ''}" data-coursework="${escapeHtml(item.id)}" data-coursework-title="${escapeHtml(item.title)}">
    <div class="coursework-card-heading">
      <label class="coursework-completion"><input type="checkbox" data-coursework-complete="${escapeHtml(item.id)}" ${item.completed ? 'checked' : ''} aria-label="${completionLabel}：${escapeHtml(item.title)}"><span data-coursework-title>${escapeHtml(item.title)}</span></label>
      <span class="coursework-deadline">${escapeHtml(formatCourseworkDeadline(item.due_at))}</span>
    </div>
    <p class="coursework-course">${escapeHtml(item.course)}${item.due_group === 'overdue' && !item.completed ? ' · 已逾期' : ''}${item.completed ? ' · 已完成' : ''}<span class="coursework-card-meta">${priority}</span></p>
    ${progress}${details}
    ${completedNote}
    ${editable ? `<div class="coursework-actions"><button type="button" class="secondary" data-coursework-edit="${escapeHtml(item.id)}">编辑</button><button type="button" class="secondary" data-coursework-delete="${escapeHtml(item.id)}">删除</button></div>` : ''}
  </article>`
}

function focusCard(item: CourseworkItem | AssignmentFocusItem, today: boolean, linkedFiles: CourseFileRecord[]): string {
  const id = escapeHtml(item.id)
  const completed = item.completed
  return `<article class="assignment-focus-card${completed ? ' is-completed' : ''}" data-assignment-focus-item="${id}">
    <div class="assignment-focus-card-heading">
      ${today
    ? `<label class="assignment-focus-completion"><input type="checkbox" data-assignment-focus-complete="${id}" ${completed ? 'checked' : ''} aria-label="${completed ? '重新打开' : '标记完成'}：${escapeHtml(item.title)}"><span>${escapeHtml(item.title)}</span></label>`
    : `<strong>${escapeHtml(item.title)}</strong>`}
      <span class="coursework-deadline">${escapeHtml(formatCourseworkDeadline(item.due_at))}</span>
    </div>
    <p class="coursework-course">${escapeHtml(item.course)}${completed ? ' · 已完成' : ''}</p>
    ${linkedFiles.length ? linkedFileButtons(linkedFiles) : ''}
    ${today
    ? `<button type="button" class="secondary assignment-focus-action" data-assignment-focus-remove="${id}">取消今日安排</button>`
    : `<button type="button" class="secondary assignment-focus-action" data-assignment-focus-add="${id}">加入清单</button>`}
  </article>`
}

function renderFocus(root: HTMLElement, focus: AssignmentFocus, linkedFiles: Map<string, CourseFileRecord[]>): void {
  const todayList = root.querySelector<HTMLElement>('#assignment-focus-today')
  const recentList = root.querySelector<HTMLElement>('#assignment-focus-recent')
  if (!todayList || !recentList) return
  todayList.innerHTML = focus.today_items.length
    ? focus.today_items.map((item) => focusCard(item, true, linkedFiles.get(String(item.id)) ?? [])).join('')
    : '<p class="coursework-empty">今天还没有安排作业。可从近期作业加入几项。</p>'
  recentList.innerHTML = focus.recent_items.length
    ? focus.recent_items.map((item) => focusCard(item, false, linkedFiles.get(String(item.id)) ?? [])).join('')
    : '<p class="coursework-empty">目前没有需要安排的近期作业。</p>'
}

function createGroupMarkup(
  items: CourseworkItem[],
  group: DueGroup,
  editable: boolean,
  linkedFiles: Map<string, CourseFileRecord[]>,
  availableFiles: CourseFileRecord[],
): string {
  const groupItems = items.filter((item) => item.due_group === group)
    .sort((first, second) => (first.due_at ?? '').localeCompare(second.due_at ?? ''))
  const label = groups.find((item) => item.id === group)?.title ?? group
  return `<section class="coursework-group" data-coursework-group="${group}">
    <div class="coursework-group-heading"><h3>${label}</h3><span>${groupItems.length} 项</span></div>
    <div class="coursework-group-list">${groupItems.length
      ? groupItems.map((item) => itemCard(
        item,
        editable,
        linkedFiles.get(String(item.id)) ?? [],
        availableFiles.filter((file) => file.course === item.course),
      )).join('')
      : `<p class="coursework-empty">${group === 'today' ? '今天没有待交作业。' : group === 'upcoming' ? '未来七天没有待交作业。' : group === 'overdue' ? '没有逾期作业。' : group === 'completed' ? '还没有已完成的作业。' : '没有更晚截止的作业。'}</p>`}</div>
  </section>`
}

export function mountCourseworkDeadlines(
  homeRoot: HTMLElement,
  managerRoot: HTMLElement,
  student: () => string,
  openManager: () => void,
): { refresh: () => Promise<void> } {
  let items: CourseworkItem[] = []
  let courses: string[] = []
  let courseFiles: CourseFileRecord[] = []
  let linkedFiles = new Map<string, CourseFileRecord[]>()
  let focus: AssignmentFocus = { recent_items: [], today_items: [] }
  let owner = ''
  let requestTimeZone = browserTimeZone()
  let weekStartDateKey = courseworkWeekDateKeys(new Date(), requestTimeZone)[0]
  let managerView: 'groups' | 'week' = 'groups'
  let editingId: number | string | null = null
  let busy = false
  let refreshSequence = 0
  const focusBusy = new Set<string>()
  const stepBusy = new Set<string>()

  homeRoot.innerHTML = `<div class="home-coursework-heading"><div><h2>课程作业</h2><p>勾选只记录本人完成，不代表已在学校系统提交；截止时间按当前设备时区显示。</p></div><div class="home-coursework-actions"><button type="button" class="secondary" data-export-coursework>导出日历 (.ics)</button><button type="button" class="secondary" data-open-coursework>管理作业</button></div></div>
    <div class="assignment-focus" aria-label="近期作业和今日学习清单">
      <section class="assignment-focus-section" aria-labelledby="assignment-focus-today-title">
        <div class="assignment-focus-heading"><h3 id="assignment-focus-today-title">今日学习清单</h3><span>未完成项明天仍会保留</span></div>
        <div id="assignment-focus-today" class="assignment-focus-list" aria-live="polite"></div>
      </section>
      <section class="assignment-focus-section" aria-labelledby="assignment-focus-recent-title">
        <div class="assignment-focus-heading"><h3 id="assignment-focus-recent-title">近期作业</h3><span>按截止时间排序 · 含逾期和未来 14 天</span></div>
        <div id="assignment-focus-recent" class="assignment-focus-list" aria-live="polite"></div>
      </section>
    </div>
    <label class="coursework-filter">按课程筛选<select id="home-course-filter"><option value="">所有课程</option></select></label>
    <div id="home-coursework-list" class="coursework-board" aria-live="polite"></div>
    <p class="coursework-feedback" data-coursework-feedback role="status"></p>`

  const renderManagerShell = () => {
    managerRoot.innerHTML = `<div class="coursework-manager">
      <h2>课程作业截止</h2>
      <p class="coursework-intro">为个人课程记录作业和提交入口。完成状态由你手动勾选，仅表示本人记录已完成，不代表学校系统已提交；本应用不会读取学校账号或提交结果。</p>
      <form id="coursework-form" class="fields coursework-form">
        <input type="hidden" name="id">
        <label>个人课程<select id="coursework-course-select" name="course" required><option value="">选择课程</option></select></label>
        <label>作业标题<input name="title" maxlength="120" required placeholder="例如：实验报告"></label>
        <label>截止日期和时间<input name="due_at" type="datetime-local" required value="${currentLocalDateTime()}"></label>
        <label>优先级<select name="priority"><option value="high">高</option><option value="medium" selected>中</option><option value="low">低</option></select></label>
        <label>提交链接（可选）<input name="submit_url" type="url" maxlength="500" placeholder="https://"></label>
        <label class="wide">备注（可选）<textarea name="notes" maxlength="1000" rows="2" placeholder="作业要求或提交说明"></textarea></label>
        <label class="wide">完成步骤（每行一步，最多 50 步）<textarea name="steps" maxlength="10000" rows="3" placeholder="例如：\n阅读题目\n整理资料\n完成并检查"></textarea></label>
        <div class="coursework-form-actions"><button type="submit" id="coursework-save">添加作业</button><button type="button" class="secondary" id="coursework-cancel-edit" hidden>取消编辑</button></div>
      </form>
      <p class="coursework-feedback" data-coursework-feedback role="status" aria-live="polite">${isOffline ? '当前使用浏览器本地保存。' : '作业数据保存在校园助手后端。'}</p>
      <div class="coursework-toolbar"><label class="coursework-filter">按课程筛选<select id="coursework-course-filter"><option value="">所有课程</option></select></label><label class="coursework-filter">截止日期从<input id="coursework-due-from" type="date" aria-label="截止日期从"></label><label class="coursework-filter">截止日期至<input id="coursework-due-to" type="date" aria-label="截止日期至"></label><button type="button" class="secondary" data-export-coursework>导出日历 (.ics)</button></div>
      <div class="coursework-view-switch" role="group" aria-label="作业视图"><button type="button" class="secondary" data-coursework-view="groups" aria-pressed="true">分组视图</button><button type="button" class="secondary" data-coursework-view="week" aria-pressed="false">周视图</button></div>
      <div id="coursework-list-view"${managerView === 'groups' ? '' : ' hidden'}><div id="coursework-groups" class="coursework-board">${groups.map(({ id }) => createGroupMarkup([], id, true, linkedFiles, courseFiles)).join('')}</div></div>
      <section id="coursework-week-view" class="coursework-week-view" aria-label="本周截止作业"${managerView === 'week' ? '' : ' hidden'}>
        <div class="coursework-week-navigation"><button type="button" class="secondary" data-coursework-week-shift="-1" aria-label="上一周">上一周</button><h3 id="coursework-week-range"></h3><button type="button" class="secondary" data-coursework-week-current>本周</button><button type="button" class="secondary" data-coursework-week-shift="1" aria-label="下一周">下一周</button></div>
        <div id="coursework-week-days" class="coursework-week-grid" aria-live="polite"></div>
      </section>
    </div>`
  }
  renderManagerShell()

  const filtered = (selectId: string) => {
    const selected = managerRoot.querySelector<HTMLSelectElement>(`#${selectId}`)?.value ?? ''
    const dueFrom = managerRoot.querySelector<HTMLInputElement>('#coursework-due-from')?.value ?? ''
    const dueTo = managerRoot.querySelector<HTMLInputElement>('#coursework-due-to')?.value ?? ''
    return items.filter((item) => {
      if (selected && item.course !== selected) return false
      if (!dueFrom && !dueTo) return true
      if (!item.due_at) return false
      const dateKey = courseworkDateKey(item.due_at, requestTimeZone)
      return (!dueFrom || dateKey >= dueFrom) && (!dueTo || dateKey <= dueTo)
    })
  }

  const renderHome = () => {
    const selected = homeRoot.querySelector<HTMLSelectElement>('#home-course-filter')?.value ?? ''
    const visible = items.filter((item) => !selected || item.course === selected)
    renderFocus(homeRoot, {
      recent_items: focus.recent_items.filter((item) => !selected || item.course === selected),
      today_items: focus.today_items.filter((item) => !selected || item.course === selected),
    }, linkedFiles)
    const board = homeRoot.querySelector<HTMLElement>('#home-coursework-list')!
    board.innerHTML = ['today', 'upcoming', 'overdue', 'completed'].map((group) => createGroupMarkup(
      visible, group as DueGroup, false, linkedFiles, courseFiles,
    )).join('')
  }

  const renderManager = () => {
    const visible = filtered('coursework-course-filter')
    const listView = managerRoot.querySelector<HTMLElement>('#coursework-list-view')!
    const weekView = managerRoot.querySelector<HTMLElement>('#coursework-week-view')!
    listView.hidden = managerView !== 'groups'
    weekView.hidden = managerView !== 'week'
    managerRoot.querySelectorAll<HTMLButtonElement>('[data-coursework-view]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.courseworkView === managerView))
    })
    const board = managerRoot.querySelector<HTMLElement>('#coursework-groups')!
    board.innerHTML = groups.map(({ id }) => createGroupMarkup(visible, id, true, linkedFiles, courseFiles)).join('')
    const weekDates = Array.from({ length: 7 }, (_, index) => offsetCourseworkDateKey(weekStartDateKey, index))
    const range = managerRoot.querySelector<HTMLElement>('#coursework-week-range')!
    range.textContent = `${formatCourseworkWeekDate(weekDates[0], { year: 'numeric', month: 'long', day: 'numeric' })} – ${formatCourseworkWeekDate(weekDates[6], { month: 'long', day: 'numeric' })}`
    const currentWeek = courseworkWeekDateKeys(new Date(), requestTimeZone)[0]
    const currentButton = managerRoot.querySelector<HTMLButtonElement>('[data-coursework-week-current]')!
    currentButton.disabled = weekStartDateKey === currentWeek
    const weekBoard = managerRoot.querySelector<HTMLElement>('#coursework-week-days')!
    weekBoard.innerHTML = weekDates.map((dateKey) => {
      const dayItems = visible.filter((item) => item.due_at && courseworkDateKey(item.due_at, requestTimeZone) === dateKey)
        .sort((first, second) => first.due_at!.localeCompare(second.due_at!))
      const dayLabel = `${formatCourseworkWeekDate(dateKey, { weekday: 'long' })} · ${formatCourseworkWeekDate(dateKey, { month: 'numeric', day: 'numeric' })}`
      return `<section class="coursework-week-day" data-coursework-day="${dateKey}"><div class="coursework-week-day-heading"><h3>${dayLabel}</h3><span>${dayItems.length} 项</span></div><div class="coursework-week-day-list">${dayItems.length
        ? dayItems.map((item) => itemCard(item, true, linkedFiles.get(String(item.id)) ?? [], courseFiles.filter((file) => file.course === item.course))).join('')
        : '<p class="coursework-empty">这天没有截止作业。</p>'}</div></section>`
    }).join('')
  }

  const populateCourses = () => {
    for (const [selectId, placeholder] of [['home-course-filter', '所有课程'], ['coursework-course-filter', '所有课程']] as const) {
      const select = managerRoot.querySelector<HTMLSelectElement>(`#${selectId}`) ?? homeRoot.querySelector<HTMLSelectElement>(`#${selectId}`)
      if (!select) continue
      const selected = select.value
      select.replaceChildren(new Option(placeholder, ''))
      for (const course of courses) select.add(new Option(course, course))
      if (courses.includes(selected)) select.value = selected
    }
    const courseSelect = managerRoot.querySelector<HTMLSelectElement>('#coursework-course-select')!
    const selected = courseSelect.value
    courseSelect.replaceChildren(new Option('选择个人课程', ''))
    for (const course of courses) courseSelect.add(new Option(course, course))
    if (courses.includes(selected)) courseSelect.value = selected
    courseSelect.disabled = courses.length === 0
    const form = managerRoot.querySelector<HTMLFormElement>('#coursework-form')!
    const save = form.querySelector<HTMLButtonElement>('#coursework-save')!
    save.disabled = courses.length === 0
  }

  const loadCourses = async (studentId: string): Promise<string[]> => {
    const response = await tool('query_course_schedule', { student_id: studentId, kind: 'course' })
    return [...new Set((response.items ?? [])
      .map((row) => String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim())
      .filter(Boolean))].sort((first, second) => first.localeCompare(second, 'zh-CN'))
  }

  const refresh = async () => {
    const currentOwner = student()
    const requestSequence = ++refreshSequence
    owner = currentOwner
    requestTimeZone = browserTimeZone()
    const [itemsResult, coursesResult, focusResult, filesResult] = await Promise.allSettled([
      listCoursework(currentOwner, '', requestTimeZone),
      loadCourses(currentOwner),
      listAssignmentFocus(currentOwner, requestTimeZone),
      listCourseFiles(currentOwner),
    ])
    if (requestSequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
    if (itemsResult.status === 'fulfilled') items = itemsResult.value.items
    else {
      items = []
      feedback(homeRoot, itemsResult.reason instanceof Error ? `作业加载失败：${itemsResult.reason.message}` : '作业加载失败。', true)
      feedback(managerRoot, itemsResult.reason instanceof Error ? `作业加载失败：${itemsResult.reason.message}` : '作业加载失败。', true)
    }
    if (coursesResult.status === 'fulfilled') courses = coursesResult.value
    else {
      courses = []
      feedback(managerRoot, coursesResult.reason instanceof Error ? `个人课程加载失败：${coursesResult.reason.message}` : '个人课程加载失败。', true)
    }
    if (focusResult.status === 'fulfilled') focus = focusResult.value
    else {
      focus = { recent_items: [], today_items: [] }
      feedback(homeRoot, focusResult.reason instanceof Error ? `今日清单加载失败：${focusResult.reason.message}` : '今日清单加载失败。', true)
    }
    if (filesResult.status === 'fulfilled') courseFiles = filesResult.value
    else {
      courseFiles = []
      linkedFiles = new Map()
      feedback(managerRoot, filesResult.reason instanceof Error ? `课程资料加载失败：${filesResult.reason.message}` : '课程资料加载失败。', true)
    }
    const courseworkForLinks = new Map(
      [...items, ...focus.recent_items, ...focus.today_items].map((item) => [String(item.id), item]),
    )
    const linkResults = await Promise.allSettled([...courseworkForLinks.values()].map(async (item) => {
      const fileIds = await linkedCourseFiles(currentOwner, String(item.id))
      const matchingFiles = courseFiles.filter((file) => fileIds.includes(file.id) && file.course === item.course)
      return [String(item.id), matchingFiles] as const
    }))
    if (requestSequence !== refreshSequence || student() !== currentOwner || owner !== currentOwner) return
    linkedFiles = new Map(linkResults.flatMap((result) => result.status === 'fulfilled' ? [result.value] : []))
    if (linkResults.some((result) => result.status === 'rejected')) {
      feedback(managerRoot, '部分作业的资料关联暂时无法加载。', true)
    }
    populateCourses()
    renderHome()
    renderManager()
  }

  const form = managerRoot.querySelector<HTMLFormElement>('#coursework-form')!
  const resetForm = () => {
    editingId = null
    form.reset()
    ;(form.elements.namedItem('due_at') as HTMLInputElement).value = currentLocalDateTime()
    ;(form.elements.namedItem('priority') as HTMLSelectElement).value = 'medium'
    ;(form.elements.namedItem('steps') as HTMLTextAreaElement).value = ''
    managerRoot.querySelector<HTMLButtonElement>('#coursework-save')!.textContent = '添加作业'
    managerRoot.querySelector<HTMLButtonElement>('#coursework-cancel-edit')!.hidden = true
  }

  const edit = (item: CourseworkItem) => {
    editingId = item.id
    ;(form.elements.namedItem('course') as HTMLSelectElement).value = item.course
    ;(form.elements.namedItem('title') as HTMLInputElement).value = item.title
    ;(form.elements.namedItem('due_at') as HTMLInputElement).value = localDateTime(item.due_at)
    ;(form.elements.namedItem('notes') as HTMLTextAreaElement).value = item.notes ?? ''
    ;(form.elements.namedItem('submit_url') as HTMLInputElement).value = item.submit_url ?? ''
    ;(form.elements.namedItem('priority') as HTMLSelectElement).value = item.priority
    ;(form.elements.namedItem('steps') as HTMLTextAreaElement).value = item.steps.map((step) => step.text).join('\n')
    managerRoot.querySelector<HTMLButtonElement>('#coursework-save')!.textContent = '保存修改'
    managerRoot.querySelector<HTMLButtonElement>('#coursework-cancel-edit')!.hidden = false
    form.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  const readInput = (): CourseworkInput => {
    const values = new FormData(form)
    const dueLocal = String(values.get('due_at') ?? '')
    const dueDate = new Date(dueLocal)
    if (!dueLocal || Number.isNaN(dueDate.getTime())) throw Error('请选择有效的截止日期和时间。')
    const submitUrl = String(values.get('submit_url') ?? '').trim()
    if (submitUrl && !safeSubmitUrl(submitUrl)) throw Error('提交链接须为有效的 HTTP 或 HTTPS 地址。')
    const stepTexts = String(values.get('steps') ?? '').split(/\r?\n/).map((step) => step.trim()).filter(Boolean)
    if (stepTexts.length > 50) throw Error('最多可添加 50 个完成步骤。')
    const existingSteps = editingId === null ? [] : items.find((item) => item.id === editingId)?.steps ?? []
    const existingByText = new Map<string, CourseworkItem['steps']>()
    for (const step of existingSteps) existingByText.set(step.text, [...(existingByText.get(step.text) ?? []), step])
    return {
      student_id: student(),
      course: String(values.get('course') ?? '').trim(),
      title: String(values.get('title') ?? '').trim(),
      due_at: dueDate.toISOString(),
      notes: String(values.get('notes') ?? '').trim(),
      submit_url: submitUrl,
      priority: String(values.get('priority') ?? 'medium') as CourseworkItem['priority'],
      steps: stepTexts.map((text) => {
        const existing = existingByText.get(text)?.shift()
        return { id: existing?.id ?? makeCourseworkStepId(), text, completed: existing?.completed ?? false }
      }),
    }
  }

  const saveSteps = async (item: CourseworkItem, steps: CourseworkItem['steps']) => {
    const key = String(item.id)
    if (stepBusy.has(key)) return
    stepBusy.add(key)
    managerRoot.querySelectorAll<HTMLInputElement>('[data-coursework-step][data-step-id]').forEach((input) => {
      if (input.dataset.courseworkStep === key) input.disabled = true
    })
    try {
      await updateCoursework(item.id, {
        student_id: student(), title: item.title, course: item.course, due_at: item.due_at,
        notes: item.notes ?? '', submit_url: item.submit_url ?? '', priority: item.priority, steps,
      })
      feedback(managerRoot, '作业步骤已保存。')
      feedback(homeRoot, '作业步骤已保存，完成进度已同步。')
      await refresh()
    } catch (error) {
      const message = error instanceof Error ? error.message : '作业步骤无法保存。'
      feedback(managerRoot, message, true)
      feedback(homeRoot, message, true)
      renderManager()
    } finally {
      stepBusy.delete(key)
    }
  }

  const updateStep = (input: HTMLInputElement) => {
    const id = input.dataset.courseworkStep
    const stepId = input.dataset.stepId
    const item = items.find((candidate) => String(candidate.id) === id)
    if (!item || !stepId) return
    void saveSteps(item, item.steps.map((step) => step.id === stepId ? { ...step, completed: input.checked } : step))
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (busy) return
    busy = true
    const button = managerRoot.querySelector<HTMLButtonElement>('#coursework-save')!
    button.disabled = true
    try {
      const fields = readInput()
      if (editingId === null) {
        await createCoursework(fields)
        feedback(managerRoot, '作业已保存。')
      } else {
        await updateCoursework(editingId, fields)
        feedback(managerRoot, '修改已保存。')
      }
      resetForm()
      await refresh()
    } catch (error) {
      feedback(managerRoot, error instanceof Error ? error.message : '作业无法保存。', true)
    } finally {
      busy = false
      button.disabled = courses.length === 0
    }
  })

  managerRoot.querySelector<HTMLButtonElement>('#coursework-cancel-edit')!.addEventListener('click', resetForm)

  const updateCompletion = async (input: HTMLInputElement) => {
    const id = input.dataset.courseworkComplete
    if (!id) return
    const item = items.find((candidate) => String(candidate.id) === id)
    if (!item) return
    input.disabled = true
    try {
      await setCourseworkCompletion(item.id, student(), input.checked)
      const message = input.checked ? '已记录为本人完成。' : '已重新打开，状态恢复为未完成。'
      feedback(homeRoot, message)
      feedback(managerRoot, message)
      await refresh()
    } catch (error) {
      input.checked = !input.checked
      const message = error instanceof Error ? error.message : '完成状态无法保存。'
      feedback(homeRoot, message, true)
      feedback(managerRoot, message, true)
    } finally {
      input.disabled = false
    }
  }

  const updateFocusCompletion = async (input: HTMLInputElement) => {
    const id = input.dataset.assignmentFocusComplete
    if (!id) return
    const item = focus.today_items.find((candidate) => String(candidate.id) === id)
    if (!item) return
    const key = String(id)
    if (focusBusy.has(key)) return
    focusBusy.add(key)
    input.disabled = true
    try {
      await setAssignmentFocusCompletion(item.id, student(), input.checked)
      feedback(homeRoot, input.checked ? '已记录为本人完成。' : '已重新打开，状态恢复为未完成。')
      await refresh()
    } catch (error) {
      input.checked = !input.checked
      feedback(homeRoot, error instanceof Error ? error.message : '完成状态无法保存。', true)
    } finally {
      input.disabled = false
      focusBusy.delete(key)
    }
  }

  const handleChange = (event: Event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-assignment-focus-complete]')) void updateFocusCompletion(target)
    if (target instanceof HTMLInputElement && target.matches('[data-coursework-complete]')) void updateCompletion(target)
    if (target instanceof HTMLInputElement && target.matches('input[data-coursework-step][data-step-id]')) updateStep(target)
    if (target instanceof HTMLInputElement && ['coursework-due-from', 'coursework-due-to'].includes(target.id)) renderManager()
    if (target instanceof HTMLSelectElement && ['home-course-filter', 'coursework-course-filter'].includes(target.id)) {
      if (target.id === 'home-course-filter') renderHome()
      else renderManager()
    }
  }
  homeRoot.addEventListener('change', handleChange)
  managerRoot.addEventListener('change', handleChange)

  managerRoot.addEventListener('submit', (event) => {
    const target = event.target
    if (!(target instanceof HTMLFormElement) || !target.matches('[data-coursework-add-step]')) return
    event.preventDefault()
    const id = target.dataset.courseworkAddStep
    const item = items.find((candidate) => String(candidate.id) === id)
    const text = String(new FormData(target).get('step') ?? '').trim()
    if (!item || !text) return
    if (item.steps.length >= 50) {
      feedback(managerRoot, '每项作业最多可添加 50 个步骤。', true)
      return
    }
    void saveSteps(item, [...item.steps, { id: makeCourseworkStepId(), text, completed: false }])
  })

  homeRoot.addEventListener('click', (event) => {
    const target = event.target as HTMLElement
    if (target.closest('[data-open-coursework]')) openManager()
    const openFileButton = target.closest<HTMLButtonElement>('[data-course-file-open]')
    if (openFileButton) {
      const file = courseFiles.find((candidate) => candidate.id === openFileButton.dataset.courseFileOpen)
      if (file) openCourseFile(file)
      return
    }
    const focusButton = target.closest<HTMLButtonElement>('[data-assignment-focus-add], [data-assignment-focus-remove]')
    if (focusButton) {
      const id = focusButton.dataset.assignmentFocusAdd ?? focusButton.dataset.assignmentFocusRemove
      if (!id || focusBusy.has(id)) return
      const adding = focusButton.hasAttribute('data-assignment-focus-add')
      const item = [...focus.recent_items, ...focus.today_items].find((candidate) => String(candidate.id) === id)
      if (!item) return
      focusBusy.add(id)
      focusButton.disabled = true
      void (async () => {
        try {
          if (adding) await addAssignmentFocus(item.id, student())
          else await removeAssignmentFocus(item.id, student())
          feedback(homeRoot, adding ? '已加入今日学习清单。' : '已取消今日安排。')
          await refresh()
        } catch (error) {
          feedback(homeRoot, error instanceof Error ? error.message : '今日安排无法保存。', true)
        } finally {
          focusBusy.delete(id)
          focusButton.disabled = false
        }
      })()
      return
    }
    if (target.closest('[data-export-coursework]')) {
      const selected = homeRoot.querySelector<HTMLSelectElement>('#home-course-filter')?.value ?? ''
      void downloadCalendar(selected, student(), homeRoot)
    }
  })

  managerRoot.addEventListener('click', async (event) => {
    const target = event.target as HTMLElement
    const viewButton = target.closest<HTMLButtonElement>('[data-coursework-view]')
    if (viewButton) {
      managerView = viewButton.dataset.courseworkView === 'week' ? 'week' : 'groups'
      renderManager()
      return
    }
    const weekShift = target.closest<HTMLButtonElement>('[data-coursework-week-shift]')
    if (weekShift) {
      weekStartDateKey = offsetCourseworkDateKey(weekStartDateKey, Number(weekShift.dataset.courseworkWeekShift) * 7)
      renderManager()
      return
    }
    if (target.closest('[data-coursework-week-current]')) {
      weekStartDateKey = courseworkWeekDateKeys(new Date(), requestTimeZone)[0]
      renderManager()
      return
    }
    const openFileButton = target.closest<HTMLButtonElement>('[data-course-file-open]')
    if (openFileButton) {
      const file = courseFiles.find((candidate) => candidate.id === openFileButton.dataset.courseFileOpen)
      if (file) openCourseFile(file)
      return
    }
    const saveFilesButton = target.closest<HTMLButtonElement>('[data-coursework-file-save]')
    if (saveFilesButton) {
      const id = saveFilesButton.dataset.courseworkFileSave
      const item = items.find((candidate) => String(candidate.id) === id)
      const card = saveFilesButton.closest<HTMLElement>('[data-coursework]')
      if (!id || !item || !card) return
      const fileIds = [...card.querySelectorAll<HTMLInputElement>('[data-coursework-file-select]:checked')]
        .map((input) => input.dataset.courseworkFileSelect)
        .filter((fileId): fileId is string => Boolean(fileId))
      const currentOwner = student()
      saveFilesButton.disabled = true
      try {
        await linkCourseFiles(currentOwner, id, item.course, fileIds)
        if (student() !== currentOwner) return
        linkedFiles = new Map(linkedFiles)
        linkedFiles.set(id, courseFiles.filter((file) => fileIds.includes(file.id) && file.course === item.course))
        renderHome()
        renderManager()
        feedback(managerRoot, '课程资料关联已保存。')
      } catch (error) {
        feedback(managerRoot, error instanceof Error ? error.message : '作业资料关联失败。', true)
        saveFilesButton.disabled = false
      }
      return
    }
    if (target.closest('[data-export-coursework]')) {
      const selected = managerRoot.querySelector<HTMLSelectElement>('#coursework-course-filter')?.value ?? ''
      void downloadCalendar(selected, student(), managerRoot)
      return
    }
    const button = target.closest<HTMLButtonElement>('[data-coursework-edit], [data-coursework-delete]')
    if (!button || busy) return
    const id = button.dataset.courseworkEdit ?? button.dataset.courseworkDelete
    const item = items.find((candidate) => String(candidate.id) === id)
    if (!item) return
    if (button.hasAttribute('data-coursework-edit')) {
      edit(item)
      return
    }
    busy = true
    button.disabled = true
    try {
      await deleteCoursework(item.id, student())
      if (editingId === item.id) resetForm()
      feedback(managerRoot, '作业已删除。')
      await refresh()
    } catch (error) {
      feedback(managerRoot, error instanceof Error ? error.message : '作业无法删除。', true)
    } finally {
      busy = false
      button.disabled = false
    }
  })

  void refresh()
  return { refresh }
}
