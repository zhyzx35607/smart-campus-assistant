import {
  createCoursework, deleteCoursework, isOffline, listCoursework, setCourseworkCompletion, tool, updateCoursework,
} from './api'
import type { CourseworkInput, CourseworkItem } from './api'
import { exportDeadlinesCalendar } from './assignment_planner'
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

function localDateTime(value: string): string {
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

function displayDateTime(value: string): string {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit',
  }).format(new Date(value))
}

function safeSubmitUrl(value: string | null): string {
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

function downloadCalendar(items: CourseworkItem[], root: HTMLElement): void {
  try {
    const assignments = items.map((item) => {
      const dueAt = new Date(item.due_at)
      const localDueAt = new Date(dueAt.getTime() - dueAt.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
      return {
        id: String(item.id), title: item.title, course: item.course, notes: item.notes ?? '',
        deadline: localDueAt.slice(0, 10), dueAt: localDueAt,
        estimatedMinutes: 1, completedMinutes: 0, completed: item.completed,
      }
    })
    const calendar = exportDeadlinesCalendar(assignments)
    const url = URL.createObjectURL(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'coursework-deadlines.ics'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    feedback(root, `已导出 ${items.length} 项课程作业日历。`)
  } catch (error) {
    feedback(root, error instanceof Error ? error.message : '日历文件无法导出。', true)
  }
}

function itemCard(item: CourseworkItem, editable: boolean): string {
  const submitUrl = safeSubmitUrl(item.submit_url)
  const completionLabel = item.completed ? '重新打开' : '标记完成'
  const completedNote = item.completed ? '<small class="coursework-completed-note">仅记录为本人已完成</small>' : ''
  return `<article class="coursework-card${item.due_group === 'overdue' ? ' is-overdue' : ''}${item.completed ? ' is-completed' : ''}" data-coursework="${escapeHtml(item.id)}" data-coursework-title="${escapeHtml(item.title)}">
    <div class="coursework-card-heading">
      <label class="coursework-completion"><input type="checkbox" data-coursework-complete="${escapeHtml(item.id)}" ${item.completed ? 'checked' : ''} aria-label="${completionLabel}：${escapeHtml(item.title)}"><span data-coursework-title>${escapeHtml(item.title)}</span></label>
      <span class="coursework-deadline">${escapeHtml(displayDateTime(item.due_at))}</span>
    </div>
    <p class="coursework-course">${escapeHtml(item.course)}${item.due_group === 'overdue' && !item.completed ? ' · 已逾期' : ''}${item.completed ? ' · 已完成' : ''}</p>
    ${item.notes ? `<p class="coursework-notes">${escapeHtml(item.notes)}</p>` : ''}
    ${submitUrl ? `<a class="coursework-submit-link" data-coursework-link href="${escapeHtml(submitUrl)}" target="_blank" rel="noopener noreferrer">打开提交链接 ↗</a>` : ''}
    ${completedNote}
    ${editable ? `<div class="coursework-actions"><button type="button" class="secondary" data-coursework-edit="${escapeHtml(item.id)}">编辑</button><button type="button" class="secondary" data-coursework-delete="${escapeHtml(item.id)}">删除</button></div>` : ''}
  </article>`
}

function createGroupMarkup(items: CourseworkItem[], group: DueGroup, editable: boolean): string {
  const groupItems = items.filter((item) => item.due_group === group)
    .sort((first, second) => first.due_at.localeCompare(second.due_at))
  const label = groups.find((item) => item.id === group)?.title ?? group
  return `<section class="coursework-group" data-coursework-group="${group}">
    <div class="coursework-group-heading"><h3>${label}</h3><span>${groupItems.length} 项</span></div>
    <div class="coursework-group-list">${groupItems.length
      ? groupItems.map((item) => itemCard(item, editable)).join('')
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
  let owner = ''
  let editingId: number | string | null = null
  let busy = false
  let refreshSequence = 0

  homeRoot.innerHTML = `<div class="home-coursework-heading"><div><h2>课程作业</h2><p>勾选只记录本人完成，不代表已在学校系统提交；截止时间按当前设备时区显示。</p></div><div class="home-coursework-actions"><button type="button" class="secondary" data-export-coursework>导出日历 (.ics)</button><button type="button" class="secondary" data-open-coursework>管理作业</button></div></div>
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
        <label>提交链接（可选）<input name="submit_url" type="url" maxlength="500" placeholder="https://"></label>
        <label class="wide">备注（可选）<textarea name="notes" maxlength="1000" rows="2" placeholder="作业要求或提交说明"></textarea></label>
        <div class="coursework-form-actions"><button type="submit" id="coursework-save">添加作业</button><button type="button" class="secondary" id="coursework-cancel-edit" hidden>取消编辑</button></div>
      </form>
      <p class="coursework-feedback" data-coursework-feedback role="status" aria-live="polite">${isOffline ? '当前使用浏览器本地保存。' : '作业数据保存在校园助手后端。'}</p>
      <div class="coursework-toolbar"><label class="coursework-filter">按课程筛选<select id="coursework-course-filter"><option value="">所有课程</option></select></label><button type="button" class="secondary" data-export-coursework>导出日历 (.ics)</button></div>
      <div id="coursework-groups" class="coursework-board">${groups.map(({ id }) => createGroupMarkup([], id, true)).join('')}</div>
    </div>`
  }
  renderManagerShell()

  const filtered = (selectId: string) => {
    const selected = managerRoot.querySelector<HTMLSelectElement>(`#${selectId}`)?.value ?? ''
    return items.filter((item) => !selected || item.course === selected)
  }

  const renderHome = () => {
    const selected = homeRoot.querySelector<HTMLSelectElement>('#home-course-filter')?.value ?? ''
    const visible = items.filter((item) => !selected || item.course === selected)
    const board = homeRoot.querySelector<HTMLElement>('#home-coursework-list')!
    board.innerHTML = ['today', 'upcoming', 'overdue', 'completed'].map((group) => createGroupMarkup(visible, group as DueGroup, false)).join('')
  }

  const renderManager = () => {
    const board = managerRoot.querySelector<HTMLElement>('#coursework-groups')!
    const visible = filtered('coursework-course-filter')
    board.innerHTML = groups.map(({ id }) => createGroupMarkup(visible, id, true)).join('')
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
    const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'
    const [itemsResult, coursesResult] = await Promise.allSettled([
      listCoursework(currentOwner, '', timeZone),
      loadCourses(currentOwner),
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
    populateCourses()
    renderHome()
    renderManager()
  }

  const form = managerRoot.querySelector<HTMLFormElement>('#coursework-form')!
  const resetForm = () => {
    editingId = null
    form.reset()
    ;(form.elements.namedItem('due_at') as HTMLInputElement).value = currentLocalDateTime()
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
    return {
      student_id: student(),
      course: String(values.get('course') ?? '').trim(),
      title: String(values.get('title') ?? '').trim(),
      due_at: dueDate.toISOString(),
      notes: String(values.get('notes') ?? '').trim(),
      submit_url: submitUrl,
    }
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

  const handleChange = (event: Event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-coursework-complete]')) void updateCompletion(target)
    if (target instanceof HTMLSelectElement && ['home-course-filter', 'coursework-course-filter'].includes(target.id)) {
      if (target.id === 'home-course-filter') renderHome()
      else renderManager()
    }
  }
  homeRoot.addEventListener('change', handleChange)
  managerRoot.addEventListener('change', handleChange)

  homeRoot.addEventListener('click', (event) => {
    const target = event.target as HTMLElement
    if (target.closest('[data-open-coursework]')) openManager()
    if (target.closest('[data-export-coursework]')) {
      const selected = homeRoot.querySelector<HTMLSelectElement>('#home-course-filter')?.value ?? ''
      downloadCalendar(items.filter((item) => !selected || item.course === selected), homeRoot)
    }
  })

  managerRoot.addEventListener('click', async (event) => {
    const target = event.target as HTMLElement
    if (target.closest('[data-export-coursework]')) {
      downloadCalendar(filtered('coursework-course-filter'), managerRoot)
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
