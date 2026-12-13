import {
  createExamItinerary, deleteExamItinerary, isOffline, listExamItinerary, tool, updateExamItinerary,
} from './api'
import type { ExamItineraryInput, ExamItineraryItem, ExamStudyPlan } from './api'
import { getLocalTimetableCourses } from './class_timetable'
import './exam_itinerary.css'

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function startMinute(item: Pick<ExamItineraryItem, 'date' | 'start'>): number {
  const [year, month, day] = item.date.split('-').map(Number)
  const [hour, minute] = item.start.split(':').map(Number)
  return Date.UTC(year, month - 1, day, hour, minute) / 60_000
}

export function findExamConflicts(items: ExamItineraryItem[]): Map<string, ExamItineraryItem[]> {
  const conflicts = new Map<string, ExamItineraryItem[]>()
  for (let firstIndex = 0; firstIndex < items.length; firstIndex += 1) {
    const first = items[firstIndex]
    const firstStart = startMinute(first)
    const firstEnd = firstStart + first.duration_minutes
    for (const second of items.slice(firstIndex + 1)) {
      const secondStart = startMinute(second)
      const secondEnd = secondStart + second.duration_minutes
      if (firstStart < secondEnd && secondStart < firstEnd) {
        const firstId = String(first.id)
        const secondId = String(second.id)
        conflicts.set(firstId, [...(conflicts.get(firstId) ?? []), second])
        conflicts.set(secondId, [...(conflicts.get(secondId) ?? []), first])
      }
    }
  }
  return conflicts
}

function displayDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number)
  return new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
    .format(new Date(year, month - 1, day, 12))
}

function formatEndTime(item: ExamItineraryItem): string {
  const [hour, minute] = item.start.slice(0, 5).split(':').map(Number)
  const endMinute = hour * 60 + minute + item.duration_minutes
  const endTime = `${String(Math.floor(endMinute % 1440 / 60)).padStart(2, '0')}:${String(endMinute % 60).padStart(2, '0')}`
  return endMinute >= 1440 ? `${endTime}（次日）` : endTime
}

function calendarDaysUntil(date: string): number {
  const [year, month, day] = date.split('-').map(Number)
  const target = Date.UTC(year, month - 1, day)
  const now = new Date()
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((target - today) / 86_400_000)
}

function itemStart(item: ExamItineraryItem): Date {
  return new Date(`${item.date}T${item.start.slice(0, 5)}:00`)
}

function timeRange(item: ExamItineraryItem): string {
  return `${item.start}–${formatEndTime(item)}（${item.duration_minutes} 分钟）`
}

function packingList(value: string | null): string {
  const items = (value ?? '').split('\n').map((line) => line.trim()).filter(Boolean)
  return items.length ? `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>` : '<p>未填写</p>'
}

function conflictNotice(related: ExamItineraryItem[]): string {
  if (!related.length) return ''
  const details = related.map((other) => {
    const name = escapeHtml(other.title)
    const date = escapeHtml(displayDate(other.date))
    const course = escapeHtml(other.course || '未关联课程')
    const time = `${escapeHtml(other.start)}–${escapeHtml(formatEndTime(other))}`
    const location = escapeHtml(other.location)
    return `<li>与「${name}」重叠 · ${date} · ${course} · ${time} · ${location}</li>`
  })
  return `<div class="exam-conflict" role="alert"><strong>时间冲突</strong><ul>${details.join('')}</ul></div>`
}

function examCard(item: ExamItineraryItem, related: ExamItineraryItem[], editable: boolean): string {
  return `<article class="exam-card${related.length ? ' has-conflict' : ''}" data-exam="${escapeHtml(item.id)}"${related.length ? ' data-exam-conflict="true"' : ''}>
    <div class="exam-card-heading"><h4>${escapeHtml(item.title)}</h4>${item.course ? `<span class="exam-course">${escapeHtml(item.course)}</span>` : '<span class="exam-course">手动填写</span>'}</div>
    <dl class="exam-details">
      <div><dt>时间</dt><dd>${escapeHtml(timeRange(item))}</dd></div>
      <div><dt>地点</dt><dd>${escapeHtml(item.location)}</dd></div>
    </dl>
    ${item.notes ? `<p class="exam-note">${escapeHtml(item.notes)}</p>` : ''}
    <div class="exam-packing"><strong>自填携带物品</strong>${packingList(item.packing_items)}</div>
    ${conflictNotice(related)}
    ${editable ? `<div class="exam-actions"><button type="button" class="secondary" data-exam-edit="${escapeHtml(item.id)}">编辑</button><button type="button" class="secondary" data-exam-delete="${escapeHtml(item.id)}">删除</button></div>` : ''}
  </article>`
}

export function mountExamItinerary(
  homeRoot: HTMLElement,
  managerRoot: HTMLElement,
  student: () => string,
  openManager: () => void,
  openRelatedCourse: (section: 'course-files' | 'exam-review', course: string) => void,
): { refresh: () => Promise<void>; setReviewPlans: (plans: ExamStudyPlan[]) => void } {
  let items: ExamItineraryItem[] = []
  let reviewPlans: ExamStudyPlan[] = []
  let homeUpcoming: ExamItineraryItem[] | undefined
  let courses: string[] = []
  let owner = ''
  let editingId: number | string | null = null
  let selectedDate = ''
  let busy = false
  let refreshGeneration = 0

  homeRoot.innerHTML = `<div class="home-exam-heading"><div><h2>最近考试</h2><p>按你登记的个人考试信息和复习计划显示。</p></div><button type="button" class="secondary" data-open-exams>管理考试</button></div>
    <div class="home-exam-next" aria-live="polite"></div>`

  managerRoot.innerHTML = `<div class="exam-itinerary-manager">
    <h2>个人考试行程</h2>
    <p class="exam-itinerary-intro">记录考试时间、地点和个人备注。打印内容由本人登记，仅供个人安排参考。</p>
    <form id="exam-itinerary-form" class="fields exam-entry">
      <input type="hidden" name="id">
      <label>关联个人课程<select name="course" id="exam-course"><option value="">不关联课程，手动填写</option></select></label>
      <label>考试名称<input name="title" maxlength="100" required placeholder="例如：期末综合考核"></label>
      <label>考试日期<input name="date" type="date" required></label>
      <label>开始时间<input name="start" type="time" value="09:00" required></label>
      <label>时长（分钟）<input name="duration_minutes" type="number" min="1" max="1440" step="1" value="120" required></label>
      <label>考试地点<input name="location" maxlength="100" required placeholder="例如：明理楼 204 教室"></label>
      <label class="wide">备注（可选）<textarea name="notes" maxlength="1000" rows="2" placeholder="个人提醒或需要确认的事项"></textarea></label>
      <label class="wide">自填携带物品（每行一项）<textarea name="packing_items" maxlength="1000" rows="3" placeholder="校园卡&#10;黑色签字笔"></textarea></label>
      <div class="exam-form-actions"><button type="submit" id="exam-save">添加考试</button><button type="button" class="secondary" id="exam-cancel-edit" hidden>取消编辑</button></div>
    </form>
    <p class="exam-feedback" data-exam-feedback role="status" aria-live="polite">${isOffline ? '考试安排保存在此浏览器中。' : '考试安排保存在校园助手后端。'}</p>
    <div class="exam-toolbar"><label class="exam-date-filter">按日期查看<select id="exam-date-filter"><option value="">全部日期</option></select></label><button type="button" class="secondary" id="print-exam-itinerary">打印个人行程单</button></div>
    <div class="exam-print-title"><h2>个人考试行程单</h2><p>由本人登记，仅供个人安排参考。</p></div>
    <div id="exam-itinerary-list" class="exam-date-list" aria-live="polite"></div>
  </div>`

  const feedback = (message: string, error = false) => {
    const target = managerRoot.querySelector<HTMLElement>('[data-exam-feedback]')!
    target.textContent = message
    target.classList.toggle('error', error)
  }

  const renderHome = () => {
    const allUpcoming = items.filter((item) => itemStart(item).getTime() >= Date.now())
      .sort((first, second) => itemStart(first).getTime() - itemStart(second).getTime())
    const upcoming = (homeUpcoming ?? allUpcoming).filter((item) => itemStart(item).getTime() >= Date.now())
      .sort((first, second) => itemStart(first).getTime() - itemStart(second).getTime())
    const upcomingReviewPlans = reviewPlans.filter((plan) => calendarDaysUntil(plan.exam_date) >= 0)
      .sort((first, second) => first.exam_date.localeCompare(second.exam_date))
    const target = homeRoot.querySelector<HTMLElement>('.home-exam-next')!
    if (!upcoming.length && !upcomingReviewPlans.length) {
      target.innerHTML = '<p class="exam-home-empty">暂时没有未开始的考试安排。</p>'
      return
    }
    const recent = upcoming.slice(0, 3)
    const recentReviewPlans = upcomingReviewPlans.slice(0, 3)
    const examCards = recent.length ? `<div class="exam-home-list">${recent.map((exam) => {
      const days = calendarDaysUntil(exam.date)
      const countdown = days === 0 ? '今天考试' : `还有 ${days} 天`
      return `<article class="exam-home-card" data-home-exam="${escapeHtml(exam.id)}"><div><span class="exam-countdown">${countdown}</span><h3>${escapeHtml(exam.title)}</h3><p>${escapeHtml(exam.course || '个人登记')}</p></div>
        <dl><div><dt>时间</dt><dd>${escapeHtml(displayDate(exam.date))} · ${escapeHtml(timeRange(exam))}</dd></div><div><dt>地点</dt><dd>${escapeHtml(exam.location)}</dd></div></dl>
        ${exam.course ? `<div class="exam-home-actions"><button type="button" class="secondary" data-open-exam-files data-course="${escapeHtml(exam.course)}">课程资料</button><button type="button" class="secondary" data-open-exam-review data-course="${escapeHtml(exam.course)}">考试复习</button></div>` : ''}</article>`
    }).join('')}</div>${allUpcoming.length > recent.length ? `<p class="exam-home-more">另有 ${allUpcoming.length - recent.length} 场后续考试，可在考试行程中查看。</p>` : ''}` : ''
    const reviewCards = recentReviewPlans.length ? `<section class="exam-home-review"><h3>复习计划倒计时</h3><div class="exam-home-list">${recentReviewPlans.map((plan) => {
      const days = calendarDaysUntil(plan.exam_date)
      const countdown = days === 0 ? '今天考试' : `还有 ${days} 天`
      const completed = plan.tasks.filter((task) => task.completed).length
      return `<article class="exam-home-card" data-home-review-plan="${escapeHtml(plan.id)}"><div><span class="exam-countdown">${countdown}</span><h3>${escapeHtml(plan.course)} · 考试复习</h3><p>${plan.tasks.length - completed} 项复习任务待完成</p></div>
        <dl><div><dt>考试日期</dt><dd><time datetime="${escapeHtml(plan.exam_date)}">${escapeHtml(plan.exam_date)} · ${escapeHtml(displayDate(plan.exam_date))}</time></dd></div><div><dt>复习进度</dt><dd>${completed}/${plan.tasks.length} 项已完成</dd></div></dl>
        <div class="exam-home-actions"><button type="button" class="secondary" data-open-exam-review data-course="${escapeHtml(plan.course)}">查看复习计划</button></div></article>`
    }).join('')}</div>${upcomingReviewPlans.length > recentReviewPlans.length ? `<p class="exam-home-more">另有 ${upcomingReviewPlans.length - recentReviewPlans.length} 个后续复习计划。</p>` : ''}</section>` : ''
    target.innerHTML = `${examCards}${reviewCards}`
  }

  const renderManager = () => {
    const target = managerRoot.querySelector<HTMLElement>('#exam-itinerary-list')!
    const dateSelect = managerRoot.querySelector<HTMLSelectElement>('#exam-date-filter')!
    const dates = [...new Set(items.map((item) => item.date))].sort()
    if (!dates.includes(selectedDate)) selectedDate = ''
    dateSelect.replaceChildren(new Option('全部日期', ''), ...dates.map((date) => new Option(displayDate(date), date)))
    dateSelect.value = selectedDate
    if (!items.length) {
      target.innerHTML = '<p class="exam-empty">还没有考试安排，请填写上方表单添加。</p>'
      return
    }
    const conflicts = findExamConflicts(items)
    const sorted = [...items].sort((first, second) => first.date.localeCompare(second.date) || first.start.localeCompare(second.start))
    const visibleDates = selectedDate ? [selectedDate] : dates
    target.innerHTML = visibleDates.map((date) => `<section class="exam-date-group"><h3>${escapeHtml(displayDate(date))}</h3><div class="exam-date-cards">${sorted
      .filter((item) => item.date === date)
      .map((item) => examCard(item, conflicts.get(String(item.id)) ?? [], true)).join('')}</div></section>`).join('')
  }

  const populateCourses = () => {
    const select = managerRoot.querySelector<HTMLSelectElement>('#exam-course')!
    const selected = select.value
    const selectedOption = selected && !courses.includes(selected) ? selected : ''
    select.replaceChildren(new Option('不关联课程，手动填写', ''))
    for (const course of courses) select.add(new Option(course, course))
    if (selectedOption) select.add(new Option(selectedOption, selectedOption))
    if (courses.includes(selected) || selectedOption) select.value = selected
  }

  const loadCourses = async (studentId: string): Promise<string[]> => {
    const response = await tool('query_course_schedule', { student_id: studentId, kind: 'course' })
    const serverCourses = (response.items ?? []).map((row) => String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim()).filter(Boolean)
    return [...new Set([...serverCourses, ...getLocalTimetableCourses()])]
      .sort((first, second) => first.localeCompare(second, 'zh-CN'))
  }

  const refresh = async () => {
    const currentOwner = student()
    const generation = ++refreshGeneration
    owner = currentOwner
    const [itemsResult, coursesResult] = await Promise.allSettled([listExamItinerary(currentOwner), loadCourses(currentOwner)])
    if (generation !== refreshGeneration || student() !== currentOwner || owner !== currentOwner) return
    if (itemsResult.status === 'fulfilled') {
      items = itemsResult.value.items
      homeUpcoming = itemsResult.value.upcoming
    } else {
      items = []
      homeUpcoming = undefined
      feedback(itemsResult.reason instanceof Error ? `考试行程加载失败：${itemsResult.reason.message}` : '考试行程加载失败。', true)
    }
    if (coursesResult.status === 'fulfilled') courses = coursesResult.value
    else {
      courses = []
      feedback(coursesResult.reason instanceof Error ? `个人课程加载失败：${coursesResult.reason.message}` : '个人课程加载失败。', true)
    }
    populateCourses()
    renderHome()
    renderManager()
  }

  const form = managerRoot.querySelector<HTMLFormElement>('#exam-itinerary-form')!
  const courseSelect = managerRoot.querySelector<HTMLSelectElement>('#exam-course')!
  const titleInput = form.elements.namedItem('title') as HTMLInputElement
  courseSelect.addEventListener('change', () => {
    titleInput.required = !courseSelect.value
    if (courseSelect.value && !titleInput.value.trim()) titleInput.value = courseSelect.value
  })

  const resetForm = () => {
    editingId = null
    form.reset()
    titleInput.required = true
    managerRoot.querySelector<HTMLButtonElement>('#exam-save')!.textContent = '添加考试'
    managerRoot.querySelector<HTMLButtonElement>('#exam-cancel-edit')!.hidden = true
  }

  const readInput = (): ExamItineraryInput => {
    const values = new FormData(form)
    const course = String(values.get('course') ?? '').trim()
    const title = String(values.get('title') ?? '').trim() || course
    return {
      student_id: student(),
      course: course || undefined,
      title,
      date: String(values.get('date') ?? ''),
      start: String(values.get('start') ?? ''),
      duration_minutes: Number(values.get('duration_minutes')),
      location: String(values.get('location') ?? '').trim(),
      notes: String(values.get('notes') ?? '').trim(),
      packing_items: String(values.get('packing_items') ?? '').trim(),
    }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (busy) return
    busy = true
    const save = managerRoot.querySelector<HTMLButtonElement>('#exam-save')!
    save.disabled = true
    try {
      const fields = readInput()
      if (!fields.title) throw Error('请填写考试名称或选择关联课程。')
      if (!Number.isInteger(fields.duration_minutes) || fields.duration_minutes < 1 || fields.duration_minutes > 1440) {
        throw Error('考试时长须为 1 至 1440 分钟。')
      }
      if (editingId === null) {
        await createExamItinerary(fields)
        feedback('考试安排已保存。')
      } else {
        await updateExamItinerary(editingId, fields)
        feedback('考试安排已修改。')
      }
      resetForm()
      await refresh()
    } catch (error) {
      feedback(error instanceof Error ? error.message : '考试安排无法保存。', true)
    } finally {
      busy = false
      save.disabled = false
    }
  })

  managerRoot.querySelector<HTMLButtonElement>('#exam-cancel-edit')!.addEventListener('click', resetForm)
  managerRoot.querySelector<HTMLButtonElement>('#print-exam-itinerary')!.addEventListener('click', () => window.print())
  managerRoot.querySelector<HTMLSelectElement>('#exam-date-filter')!.addEventListener('change', (event) => {
    selectedDate = (event.currentTarget as HTMLSelectElement).value
    renderManager()
  })

  managerRoot.addEventListener('click', async (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-exam-edit], [data-exam-delete]')
    if (!button) return
    const id = button.dataset.examEdit ?? button.dataset.examDelete
    const item = items.find((candidate) => String(candidate.id) === id)
    if (!item) return
    if (button.hasAttribute('data-exam-edit')) {
      editingId = item.id
      if (item.course && !Array.from(courseSelect.options).some((option) => option.value === item.course)) {
        courseSelect.add(new Option(item.course, item.course))
      }
      const values = new FormData(form)
      values.set('id', String(item.id))
      values.set('course', item.course ?? '')
      values.set('title', item.title)
      values.set('date', item.date)
      values.set('start', item.start.slice(0, 5))
      values.set('duration_minutes', String(item.duration_minutes))
      values.set('location', item.location)
      values.set('notes', item.notes ?? '')
      values.set('packing_items', item.packing_items ?? '')
      for (const [name, value] of values) {
        const field = form.elements.namedItem(name)
        if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement || field instanceof HTMLSelectElement) field.value = String(value)
      }
      titleInput.required = !courseSelect.value
      managerRoot.querySelector<HTMLButtonElement>('#exam-save')!.textContent = '保存修改'
      managerRoot.querySelector<HTMLButtonElement>('#exam-cancel-edit')!.hidden = false
      form.scrollIntoView({ behavior: 'smooth', block: 'start' })
      return
    }
    if (busy) return
    busy = true
    button.disabled = true
    try {
      await deleteExamItinerary(item.id, student())
      if (String(editingId) === String(item.id)) resetForm()
      feedback('考试安排已删除。')
      await refresh()
    } catch (error) {
      feedback(error instanceof Error ? error.message : '考试安排无法删除。', true)
    } finally {
      busy = false
      button.disabled = false
    }
  })

  homeRoot.addEventListener('click', (event) => {
    const target = event.target as HTMLElement
    if (target.closest('[data-open-exams]')) {
      openManager()
      return
    }
    const action = target.closest<HTMLButtonElement>('[data-open-exam-files], [data-open-exam-review]')
    const course = action?.dataset.course
    if (action && course) openRelatedCourse(action.hasAttribute('data-open-exam-files') ? 'course-files' : 'exam-review', course)
  })

  const setReviewPlans = (plans: ExamStudyPlan[]) => {
    reviewPlans = plans
    renderHome()
  }

  return { refresh, setReviewPlans }
}
