import './study_sessions.css'

type StudySourceType = 'course' | 'coursework' | 'exam' | 'scheduled_exam'

interface StudySource {
  source_type: StudySourceType
  source_id: number | string
  title: string
  course?: string | null
  due_date?: string | null
}

interface StudyTask {
  id: number | string
  plan_id: number | string
  title: string
  date: string
  estimated_minutes: number
  completed: boolean
  source_title: string
  source_type: StudySourceType
  course?: string | null
  due_date?: string | null
}

interface StageDraft {
  title: string
  date: string
  estimated_minutes: number
}

const sourceLabels: Record<StudySourceType, string> = {
  course: '课程',
  coursework: '作业',
  exam: '个人考试',
  scheduled_exam: '课表考试',
}

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

function localToday(): string {
  const date = new Date()
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 10)
}

function dateAfter(days: number): string {
  const date = new Date(`${localToday()}T12:00:00`)
  date.setDate(date.getDate() + days)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

function apiBase(): string {
  const launch = new URLSearchParams(typeof window === 'undefined' ? '' : window.location.hash.slice(1))
  return (import.meta.env.VITE_API_BASE_URL || launch.get('api_base') || '').replace(/\/$/, '')
}

async function apiRequest<T>(path: string, payload?: unknown, method = 'GET'): Promise<T> {
  const response = await fetch(apiBase() + path, {
    method,
    ...(payload === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => null) as { detail?: unknown } | null
    throw Error(typeof problem?.detail === 'string' ? problem.detail : `请求未完成（${response.status}）。`)
  }
  return response.json() as Promise<T>
}

function sourceKey(source: StudySource): string {
  return `${source.source_type}|${source.source_id}`
}

function taskLabel(task: StudyTask): string {
  return `${task.source_title} · ${task.title}`
}

function dateWindow(): { start: string; end: string } {
  return { start: localToday(), end: dateAfter(6) }
}

export function mountStudySessions(
  root: HTMLElement,
  todayList: HTMLElement,
  student: () => string,
): { refresh: () => Promise<void> } {
  let sources: StudySource[] = []
  let tasks: StudyTask[] = []
  let upcomingTasks: StudyTask[] = []
  let selectedDate = localToday()
  let feedback = ''
  let homeFeedback = ''
  let error = false
  let loading = false
  let stages: StageDraft[] = [
    { title: '整理重点', date: localToday(), estimated_minutes: 30 },
    { title: '完成练习', date: dateAfter(1), estimated_minutes: 45 },
    { title: '查漏补缺', date: dateAfter(2), estimated_minutes: 30 },
  ]
  let refreshVersion = 0

  const setFeedback = (message: string, isError = false) => {
    feedback = message
    error = isError
    const output = root.querySelector<HTMLElement>('[data-study-sessions-feedback]')
    if (output) {
      output.textContent = feedback
      output.classList.toggle('error', error)
    }
  }

  const stageMarkup = () => stages.map((stage, index) => `<article class="study-session-stage" data-study-session-stage="${index}">
    <label>阶段名称<input type="text" data-stage-title="${index}" data-testid="study-session-stage-title-${index}" value="${escapeHtml(stage.title)}" maxlength="120" required></label>
    <label>安排日期<input type="date" data-stage-date="${index}" value="${escapeHtml(stage.date)}" min="${escapeHtml(localToday())}" required></label>
    <label>预计用时（分钟）<input type="number" data-stage-minutes="${index}" value="${escapeHtml(stage.estimated_minutes)}" min="1" max="1440" step="1" required></label>
    <button class="secondary" type="button" data-stage-remove="${index}" ${stages.length <= 1 ? 'disabled' : ''}>移除阶段</button>
  </article>`).join('')

  const taskMarkup = (task: StudyTask, home = false) => `<article class="study-session-task${task.completed ? ' is-complete' : ''}" data-testid="study-session-${home ? 'home-' : ''}task-${escapeHtml(task.id)}">
    <label class="study-session-task-check"><input type="checkbox" data-session-complete="${escapeHtml(task.id)}" data-testid="study-session-${home ? 'home-' : ''}task-complete-${escapeHtml(task.id)}" ${task.completed ? 'checked' : ''} aria-label="完成${escapeHtml(taskLabel(task))}">
      <span><strong>${escapeHtml(task.title)}</strong><small>${escapeHtml(task.source_title)} · ${escapeHtml(sourceLabels[task.source_type] ?? task.source_type)} · ${escapeHtml(task.estimated_minutes)} 分钟</small></span>
    </label>
    ${home ? `<time datetime="${escapeHtml(task.date)}">${escapeHtml(task.date)}</time>` : ''}
  </article>`

  const renderTasks = () => {
    const dailyTasks = tasks.filter((task) => task.date === selectedDate)
    const content = dailyTasks.length
      ? dailyTasks.map((task) => taskMarkup(task)).join('')
      : `<p class="study-sessions-empty">${loading ? '正在加载安排…' : `${escapeHtml(selectedDate)} 没有复习任务。`}</p>`
    const dateControl = root.querySelector<HTMLInputElement>('[data-testid="study-session-date"]')
    const list = root.querySelector<HTMLElement>('[data-study-session-task-list]')
    if (dateControl && dateControl.value !== selectedDate) dateControl.value = selectedDate
    if (list) list.innerHTML = content
  }

  const render = () => {
    const sourcesMarkup = sources.map((source) => {
      const description = [source.course, source.due_date].filter(Boolean).join(' · ')
      return `<option value="${escapeHtml(sourceKey(source))}">${escapeHtml(sourceLabels[source.source_type] ?? source.source_type)}：${escapeHtml(source.title)}${description ? `（${escapeHtml(description)}）` : ''}</option>`
    }).join('')
    const dateTasks = tasks.filter((task) => task.date === selectedDate)
    root.innerHTML = `<section class="study-sessions-manager" aria-labelledby="study-sessions-heading">
      <div class="study-sessions-header"><div><h2 id="study-sessions-heading">复习计划</h2><p>从课程、作业或考试拆分每天可完成的复习任务。</p></div></div>
      <p class="study-sessions-feedback${error ? ' error' : ''}" data-study-sessions-feedback role="status">${escapeHtml(feedback)}</p>
      <form class="study-sessions-create" data-study-session-form>
        <label>复习来源<select name="source" data-testid="study-session-source" required ${sources.length ? '' : 'disabled'}>
          <option value="">${sources.length ? '选择课程、作业或考试' : '暂时没有可用来源'}</option>${sourcesMarkup}
        </select></label>
        <div class="study-session-stages-heading"><h3>分阶段任务</h3><button class="secondary" type="button" data-stage-add ${sources.length ? '' : 'disabled'}>添加阶段</button></div>
        <div class="study-session-stages">${stageMarkup()}</div>
        <button type="submit" data-testid="study-session-create" ${sources.length ? '' : 'disabled'}>创建复习计划</button>
      </form>
      <section class="study-session-day-browser" aria-labelledby="study-session-day-heading">
        <div class="study-session-day-heading"><div><h3 id="study-session-day-heading">按日期浏览</h3><p>${dateTasks.filter((task) => task.completed).length}/${dateTasks.length} 项已完成</p></div>
          <label>查看日期<input type="date" data-testid="study-session-date" value="${escapeHtml(selectedDate)}"></label>
        </div>
        <div class="study-session-day-list" data-study-session-task-list>${dateTasks.length ? dateTasks.map((task) => taskMarkup(task)).join('') : `<p class="study-sessions-empty">${loading ? '正在加载安排…' : `${escapeHtml(selectedDate)} 没有复习任务。`}</p>`}</div>
      </section>
    </section>`
  }

  const renderHome = () => {
    const window = dateWindow()
    const nextTasks = upcomingTasks
      .filter((task) => task.date >= window.start && task.date <= window.end)
      .sort((left, right) => left.date.localeCompare(right.date) || String(left.id).localeCompare(String(right.id)))
    todayList.innerHTML = `<section class="home-study-sessions" aria-labelledby="home-study-sessions-heading">
      <div class="home-study-sessions-heading"><div><h2 id="home-study-sessions-heading">近期复习安排</h2><p>未来七天的每日复习任务</p></div><a href="#study-sessions" data-open-study-sessions>查看计划</a></div>
      <p class="study-sessions-feedback${error ? ' error' : ''}" role="status">${escapeHtml(homeFeedback)}</p>
      <div class="home-study-sessions-list">${nextTasks.length ? nextTasks.map((task) => taskMarkup(task, true)).join('') : '<p class="study-sessions-empty">未来七天没有复习任务。</p>'}</div>
    </section>`
  }

  const readStageDrafts = (): StageDraft[] => stages.map((stage, index) => ({
    title: root.querySelector<HTMLInputElement>(`[data-stage-title="${index}"]`)?.value.trim() ?? stage.title,
    date: root.querySelector<HTMLInputElement>(`[data-stage-date="${index}"]`)?.value ?? stage.date,
    estimated_minutes: Number(root.querySelector<HTMLInputElement>(`[data-stage-minutes="${index}"]`)?.value ?? stage.estimated_minutes),
  }))

  const setCompletion = async (taskId: string, completed: boolean) => {
    const owner = student()
    try {
      await apiRequest(`/api/study-sessions/tasks/${encodeURIComponent(taskId)}`, {
        student_id: owner,
        completed,
      }, 'PATCH')
      homeFeedback = completed ? '复习任务已标记完成。' : '复习任务已重新打开。'
      await refresh()
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : '更新复习状态失败。'
      setFeedback(`更新失败：${message}`, true)
      homeFeedback = `更新失败：${message}`
      render()
      renderTasks()
      renderHome()
    }
  }

  root.addEventListener('input', (event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-testid="study-session-date"]')) {
      selectedDate = target.value || localToday()
      void refresh()
    }
  })

  root.addEventListener('change', (event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-session-complete]')) {
      void setCompletion(target.dataset.sessionComplete ?? '', target.checked)
    }
  })

  todayList.addEventListener('change', (event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.matches('[data-session-complete]')) {
      void setCompletion(target.dataset.sessionComplete ?? '', target.checked)
    }
  })

  root.addEventListener('click', (event) => {
    const target = event.target
    if (!(target instanceof HTMLElement)) return
    if (target.closest('[data-stage-add]')) {
      stages = readStageDrafts()
      stages.push({ title: '', date: localToday(), estimated_minutes: 30 })
      render()
    } else if (target.closest('[data-stage-remove]')) {
      const button = target.closest<HTMLButtonElement>('[data-stage-remove]')
      const index = Number(button?.dataset.stageRemove)
      if (!Number.isInteger(index) || stages.length <= 1) return
      stages = readStageDrafts().filter((_, stageIndex) => stageIndex !== index)
      render()
    }
  })

  root.addEventListener('submit', (event) => {
    if (!(event.target instanceof HTMLFormElement) || !event.target.matches('[data-study-session-form]')) return
    event.preventDefault()
    void (async () => {
      stages = readStageDrafts()
      const form = event.target as HTMLFormElement
      const chosen = new FormData(form).get('source')?.toString() ?? ''
      const source = sources.find((candidate) => sourceKey(candidate) === chosen)
      if (!source) {
        setFeedback('请选择一个已有课程、作业或考试。', true)
        return
      }
      if (stages.some((stage) => !stage.title || !/^\d{4}-\d{2}-\d{2}$/.test(stage.date) || stage.date < localToday()
        || !Number.isSafeInteger(stage.estimated_minutes) || stage.estimated_minutes < 1 || stage.estimated_minutes > 1440)) {
        setFeedback('请检查每个阶段的名称、日期和估时（1 到 1440 分钟）。', true)
        return
      }
      const owner = student()
      try {
        await apiRequest('/api/study-sessions', {
          student_id: owner,
          source_type: source.source_type,
          source_id: source.source_id,
          tasks: stages,
        }, 'POST')
        selectedDate = stages[0]?.date ?? localToday()
        homeFeedback = '复习计划已创建。'
        setFeedback('复习计划已创建。')
        await refresh()
      } catch (reason) {
        setFeedback(reason instanceof Error ? `创建失败：${reason.message}` : '创建复习计划失败。', true)
      }
    })()
  })

  const refresh = async () => {
    const owner = student()
    const version = ++refreshVersion
    if (!apiBase()) {
      sources = []
      tasks = []
      upcomingTasks = []
      feedback = '请连接校园助手后端后创建和保存复习计划。'
      homeFeedback = '连接校园助手后端后可查看复习安排。'
      error = false
      render()
      renderHome()
      return
    }
    loading = true
    render()
    const dailyParams = new URLSearchParams({ student_id: owner, date: selectedDate })
    const allParams = new URLSearchParams({ student_id: owner })
    const [sourceResult, dailyResult, allResult] = await Promise.allSettled([
      apiRequest<{ items: StudySource[] }>(`/api/study-sessions/sources?${new URLSearchParams({ student_id: owner })}`),
      apiRequest<{ items: StudyTask[] }>(`/api/study-sessions?${dailyParams}`),
      apiRequest<{ items: StudyTask[] }>(`/api/study-sessions?${allParams}`),
    ])
    if (version !== refreshVersion || student() !== owner) return
    if (sourceResult.status === 'fulfilled') sources = sourceResult.value.items
    if (dailyResult.status === 'fulfilled') tasks = dailyResult.value.items
    if (allResult.status === 'fulfilled') upcomingTasks = allResult.value.items
    const failures = [sourceResult, dailyResult, allResult].filter((result) => result.status === 'rejected')
    if (failures.length) {
      const reason = failures[0].status === 'rejected' ? failures[0].reason : null
      feedback = reason instanceof Error ? `复习安排加载失败：${reason.message}` : '复习安排加载失败。'
      homeFeedback = feedback
      error = true
    } else {
      if (!feedback || error) feedback = ''
      error = false
    }
    loading = false
    render()
    renderTasks()
    renderHome()
  }

  render()
  renderHome()
  return { refresh }
}
