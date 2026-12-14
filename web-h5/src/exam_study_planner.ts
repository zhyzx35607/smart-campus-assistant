import {
  createExamStudyPlan, downloadExamStudyPlan, isOffline, listExamStudyPlans, moveExamStudyTask, removeExamStudyTask,
  rescheduleExamStudyPlan, setExamStudyTaskCompletion, tool, updateExamStudyPlanAvailability,
} from './api'
import type { ExamStudyPlan, ExamStudyPlanInput, ExamStudyTask } from './api'
import './exam_study_planner.css'

const weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function localToday(): string {
  const date = new Date()
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 10)
}

function addDays(date: string, count: number): string {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + count)).toISOString().slice(0, 10)
}

function chapterInput(value: string): ExamStudyPlanInput['chapters'] {
  return value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
    const match = line.match(/^(.+?)[,，]\s*(\d+)$/)
    if (!match) throw Error('章节请按“章节名称，预计分钟数”逐行填写。')
    const estimated_minutes = Number(match[2])
    if (!Number.isSafeInteger(estimated_minutes) || estimated_minutes < 1 || estimated_minutes > 10000) {
      throw Error('每章预计用时须为 1 到 10000 分钟的整数。')
    }
    return { name: match[1].trim(), estimated_minutes }
  })
}

function availabilityInput(form: HTMLFormElement): number[] {
  const values = new FormData(form).getAll('availability').map(Number)
  if (values.length !== 7 || values.some((value) => !Number.isInteger(value) || value < 0 || value > 1440)) {
    throw Error('请为星期一至星期日填写 0 到 1440 分钟的整数。')
  }
  return values
}

function taskName(task: ExamStudyTask): string {
  return `${task.chapter}${task.parts > 1 ? `（第 ${task.part}/${task.parts} 段）` : ''}`
}

export function mountExamStudyPlanner(
  root: HTMLElement,
  todayList: HTMLElement,
  student: () => string,
  updateHomeExamPlans: (plans: ExamStudyPlan[]) => void,
): { refresh: () => Promise<void> } {
  let plans: ExamStudyPlan[] = []
  let courses: string[] = []
  let feedback = ''
  let homeFeedback = ''
  let homeFeedbackIsError = false

  const setFeedback = (message: string, error = false) => {
    feedback = message
    const output = root.querySelector<HTMLElement>('#review-feedback')
    if (output) {
      output.textContent = message
      output.classList.toggle('error', error)
    }
  }

  const dayFields = (values: number[], name = 'availability') => `<div class="review-weekly-grid">${weekdays.map((day, index) => `
    <label>${day}<input type="number" name="${name}" min="0" max="1440" step="15" value="${escapeHtml(values[index] ?? 0)}" required></label>
  `).join('')}</div>`

  const renderTask = (plan: ExamStudyPlan, task: ExamStudyTask) => {
    const dateLabel = task.scheduled_date ?? '尚未安排'
    const overdue = !task.completed && task.scheduled_date !== null && task.scheduled_date < localToday()
    return `<article class="review-task ${task.completed ? 'is-complete' : ''}" data-review-task="${task.id}" data-review-plan="${plan.id}">
      <label class="review-task-check"><input type="checkbox" data-review-complete="${task.id}" ${task.completed ? 'checked' : ''} aria-label="完成${escapeHtml(taskName(task))}">
        <span><strong>${escapeHtml(taskName(task))}</strong><small>${escapeHtml(task.estimated_minutes)} 分钟 · ${escapeHtml(dateLabel)}${overdue ? ' · 已逾期' : ''}${task.completed_at ? ` · 完成于 ${escapeHtml(task.completed_at.slice(0, 16).replace('T', ' '))}` : ''}</small></span>
      </label>
      <div class="review-task-actions">
        <label>安排日期<input type="date" data-review-date="${task.id}" value="${escapeHtml(task.scheduled_date ?? '')}" min="${escapeHtml(localToday())}" max="${escapeHtml(addDays(plan.exam_date, -1))}" ${task.completed ? 'disabled' : ''} aria-label="${escapeHtml(taskName(task))}安排日期"></label>
        <button type="button" class="secondary" data-review-remove="${task.id}" ${task.completed ? 'disabled' : ''}>移除任务</button>
      </div>
    </article>`
  }

  const renderPlan = (plan: ExamStudyPlan) => {
    const plannedDays = plan.days.filter((day) => day.planned_minutes > 0)
    const tasks = plan.tasks.map((task) => renderTask(plan, task)).join('')
    return `<article class="review-plan" data-review-plan-card="${plan.id}">
      <header class="review-plan-header"><div><h3>${escapeHtml(plan.course)}</h3><p>考试日期 ${escapeHtml(plan.exam_date)} · ${plan.tasks.filter((task) => task.completed).length}/${plan.tasks.length} 项已完成</p></div>
        <div class="review-plan-actions"><button type="button" class="secondary" data-review-export="${plan.id}">导出日历 (.ics)</button><button type="button" data-review-reschedule="${plan.id}">重新安排未完成任务</button></div></header>
      ${plan.shortfall_minutes > 0 ? `<p class="notice error review-shortfall">还有 ${escapeHtml(plan.shortfall_minutes)} 分钟无法安排。请移除章节或增加每周可用时间。</p>` : ''}
      <div class="review-days" aria-label="每日复习总时长">${plannedDays.length ? plannedDays.map((day) => `<span><strong>${escapeHtml(day.date)}</strong> ${escapeHtml(day.planned_minutes)} 分钟 / 可用 ${escapeHtml(day.available_minutes)} 分钟</span>`).join('') : '<p class="notice">还没有已安排的复习时段。</p>'}</div>
      <div class="review-tasks">${tasks || '<p class="notice">没有待复习章节。</p>'}</div>
      <details class="review-availability"><summary>调整每周可用时间</summary>
        <form data-review-availability="${plan.id}">${dayFields(plan.weekly_availability)}<button class="secondary">保存可用时间并重排</button></form>
      </details>
    </article>`
  }

  const render = () => {
    const initialAvailability = [60, 60, 60, 60, 60, 0, 0]
    root.innerHTML = `<p id="review-feedback" class="notice" role="status">${escapeHtml(feedback)}</p>
      <form id="review-create-form" class="review-create-form">
        <div class="fields">
          <label>个人课程<select name="course" required ${isOffline ? 'disabled' : ''}><option value="">${courses.length ? '选择课程' : '未找到个人课程'}</option>${courses.map((course) => `<option value="${escapeHtml(course)}">${escapeHtml(course)}</option>`).join('')}</select></label>
          <label>考试日期<input type="date" name="exam_date" min="${escapeHtml(addDays(localToday(), 1))}" value="${escapeHtml(addDays(localToday(), 14))}" required></label>
        </div>
        <label class="review-chapters">复习章节及预计用时<textarea name="chapters" rows="4" required placeholder="函数与极限，90&#10;导数，60"></textarea><small>每行填写一章，格式为“章节名称，分钟数”。</small></label>
        <fieldset class="review-availability-fields"><legend>每周各天可用时间（分钟）</legend>${dayFields(initialAvailability)}</fieldset>
        <button ${isOffline || !courses.length ? 'disabled' : ''}>生成复习计划</button>
      </form>
      <div class="review-plan-list">${plans.length ? plans.map(renderPlan).join('') : `<p class="notice">${isOffline ? '连接后端后可保存复习计划。' : '还没有复习计划。'}</p>`}</div>`
  }

  const renderHomeReview = () => {
    const today = localToday()
    const lastDay = addDays(today, 6)
    const tasks = plans.flatMap((plan) => plan.tasks
      .filter((task) => task.scheduled_date !== null && task.scheduled_date >= today && task.scheduled_date <= lastDay)
      .map((task) => ({ plan, task })))
      .sort((first, second) => (first.task.scheduled_date ?? '').localeCompare(second.task.scheduled_date ?? ''))
    todayList.innerHTML = `<p id="today-review-feedback" class="notice ${homeFeedbackIsError ? 'error' : ''}" role="status">${escapeHtml(homeFeedback)}</p>${tasks.length ? tasks.map(({ plan, task }) => `<label class="today-review-task ${task.completed ? 'is-complete' : ''}">
      <input type="checkbox" data-home-review-complete="${task.id}" data-review-plan="${plan.id}" ${task.completed ? 'checked' : ''} aria-label="完成${escapeHtml(taskName(task))}">
      <span><strong>${escapeHtml(plan.course)} · ${escapeHtml(taskName(task))}</strong><small>${escapeHtml(task.scheduled_date)} · ${escapeHtml(task.estimated_minutes)} 分钟${task.completed ? ' · 已完成' : ''}</small></span>
    </label>`).join('') : '<p class="notice">未来 7 天没有安排复习任务。</p>'}`
  }

  const updatePlan = (plan: ExamStudyPlan, message: string) => {
    const index = plans.findIndex((current) => current.id === plan.id)
    if (index < 0) plans = [...plans, plan]
    else plans[index] = plan
    feedback = message
    render()
    renderHomeReview()
    updateHomeExamPlans(plans)
  }

  const refresh = async () => {
    const owner = student()
    if (isOffline) {
      plans = []
      courses = []
      feedback = '请连接校园助手后端后创建和保存复习计划。'
      render()
      renderHomeReview()
      updateHomeExamPlans(plans)
      return
    }
    const [planResult, courseResult] = await Promise.allSettled([
      listExamStudyPlans(owner),
      tool('query_course_schedule', { student_id: owner, kind: 'course' }),
    ])
    if (student() !== owner) return
    if (planResult.status === 'fulfilled') plans = planResult.value.items
    else feedback = planResult.reason instanceof Error ? `复习计划加载失败：${planResult.reason.message}` : '复习计划加载失败。'
    if (courseResult.status === 'fulfilled') {
      courses = [...new Set((courseResult.value.items ?? []).map((row) => String(row.title ?? row.course ?? row.course_name ?? row.name ?? '').trim()).filter(Boolean))]
    } else {
      courses = []
      if (planResult.status === 'fulfilled') feedback = '个人课程加载失败，请检查后端连接后重试。'
    }
    render()
    renderHomeReview()
    updateHomeExamPlans(plans)
  }

  root.addEventListener('submit', async (event) => {
    const form = event.target
    if (!(form instanceof HTMLFormElement)) return
    event.preventDefault()
    try {
      if (form.id === 'review-create-form') {
        const fields = new FormData(form)
        const course = String(fields.get('course') ?? '').trim()
        const exam_date = String(fields.get('exam_date') ?? '')
        const chapters = chapterInput(String(fields.get('chapters') ?? ''))
        if (!course || !chapters.length) throw Error('请选择个人课程并填写至少一章复习内容。')
        const weekly_availability = availabilityInput(form)
        const response = await createExamStudyPlan({ student_id: student(), course, exam_date, weekly_availability, chapters })
        updatePlan(response.item, '复习计划已保存。')
      } else {
        const planId = Number(form.dataset.reviewAvailability)
        const weekly_availability = availabilityInput(form)
        const response = await updateExamStudyPlanAvailability(planId, student(), weekly_availability)
        updatePlan(response.item, '每周可用时间已更新，未完成任务已重新安排。')
      }
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : '复习计划无法保存。', true)
    }
  })

  const complete = async (input: HTMLInputElement) => {
    const fromHome = input.hasAttribute('data-home-review-complete')
    const task = input.closest<HTMLElement>('[data-review-task]')
    const planId = Number(task?.dataset.reviewPlan ?? input.dataset.reviewPlan)
    const taskId = Number(input.dataset.reviewComplete ?? input.dataset.homeReviewComplete)
    try {
      const response = await setExamStudyTaskCompletion(planId, taskId, student(), input.checked)
      if (fromHome) {
        homeFeedback = input.checked ? '学习进度已保存。' : '任务已恢复为未完成。'
        homeFeedbackIsError = false
      }
      updatePlan(response.item, input.checked ? '学习进度已保存。' : '任务已恢复为未完成。')
    } catch (error) {
      const message = error instanceof Error ? error.message : '学习进度无法保存。'
      input.checked = !input.checked
      if (fromHome) {
        homeFeedback = message
        homeFeedbackIsError = true
        renderHomeReview()
      } else setFeedback(message, true)
    }
  }

  root.addEventListener('change', async (event) => {
    const target = event.target
    if (!(target instanceof HTMLInputElement)) return
    if (target.matches('[data-review-complete]')) await complete(target)
    if (target.matches('[data-review-date]') && target.value) {
      const task = target.closest<HTMLElement>('[data-review-task]')
      try {
        const response = await moveExamStudyTask(Number(task?.dataset.reviewPlan), Number(target.dataset.reviewDate), student(), target.value)
        updatePlan(response.item, '复习日期已更新。')
      } catch (error) {
        setFeedback(error instanceof Error ? error.message : '复习日期无法调整。', true)
        await refresh()
      }
    }
  })

  todayList.addEventListener('change', (event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-home-review-complete]')) void complete(target)
  })

  root.addEventListener('click', async (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-review-reschedule], [data-review-remove], [data-review-export]')
    if (!button) return
    button.disabled = true
    try {
      const task = button.closest<HTMLElement>('[data-review-task]')
      const planId = Number(button.dataset.reviewReschedule ?? button.dataset.reviewExport ?? task?.dataset.reviewPlan)
      if (button.dataset.reviewExport) {
        await downloadExamStudyPlan(planId, student())
        setFeedback('考试复习计划日历已导出。')
      } else {
        const result = button.dataset.reviewReschedule
          ? await rescheduleExamStudyPlan(planId, student())
          : await removeExamStudyTask(planId, Number(button.dataset.reviewRemove), student())
        updatePlan(result.item, button.dataset.reviewReschedule ? '未完成任务已重新安排，已完成记录保留。' : '未完成章节已移除。')
      }
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : '操作未完成。', true)
    } finally {
      if (button.isConnected) button.disabled = false
    }
  })

  render()
  renderHomeReview()
  return { refresh }
}
