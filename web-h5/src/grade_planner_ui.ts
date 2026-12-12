import {
  calculateGradePlan, listGradePlans, loadGradePlan, saveGradePlan,
} from './grade_planner'
import type { GradeComponent, GradePlanResult } from './grade_planner'
import './grade_planner_ui.css'

const escapeHtml = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, (character) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[character] ?? character))

const defaultComponents = (): GradeComponent[] => [
  { id: 'regular', name: '平时分', weight: 40, score: null },
  { id: 'final', name: '期末考试', weight: 60, score: null },
]

function newComponentId(): string {
  return `grade-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
}

function showNumber(value: number): string {
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 100) / 100)
}

function renderComponents(components: GradeComponent[]): string {
  return components.map((component) => `<article class="grade-component" data-grade-component="${escapeHtml(component.id)}">
    <label>考核项目<input name="component-name" maxlength="80" value="${escapeHtml(component.name)}" required></label>
    <label>权重（%）<input name="component-weight" type="number" min="0" max="100" step="0.01" value="${escapeHtml(component.weight)}" required></label>
    <label class="grade-pending"><input name="component-pending" type="checkbox" ${component.score === null ? 'checked' : ''}>未出分</label>
    <label>成绩（百分制）<input name="component-score" type="number" min="0" max="100" step="0.01" value="${component.score === null ? '' : escapeHtml(component.score)}" ${component.score === null ? 'disabled' : ''}></label>
    <button type="button" class="secondary" data-grade-remove="${escapeHtml(component.id)}" aria-label="删除${escapeHtml(component.name || '考核项目')}">删除</button>
  </article>`).join('')
}

export function mountGradePlanner(
  root: HTMLElement,
  studentId: () => string,
  openCourse: (course: string) => void = () => undefined,
  onCourseChange: (course: string) => void = () => undefined,
): { refresh: (course?: string) => void; refreshHome: () => void } {
  let activeComponents = defaultComponents()
  let activeTarget = 86

  const renderForm = (course: string, components = defaultComponents(), target = 86, message = '请按课程大纲填写权重；未出分项目不会按 0 分计入。') => {
    activeComponents = components
    activeTarget = target
    root.innerHTML = `<div class="grade-planner">
      <h2>课程成绩目标</h2>
      <p class="grade-planner-note">使用百分制，按各考核项目的权重计算。未出分和已录入 0 分会分别显示；试算结果仅供参考，不代表学校最终成绩。</p>
      <form id="grade-plan-form">
        <div class="grade-plan-heading">
          <label>课程名称<input name="course-name" maxlength="100" value="${escapeHtml(course)}" placeholder="例如：高等数学" required></label>
          <label>目标总评<input name="target-score" type="number" min="0" max="100" step="0.01" value="${escapeHtml(target)}" required></label>
        </div>
        <div id="grade-components">${renderComponents(components)}</div>
        <div class="grade-actions"><button type="button" class="secondary" data-grade-add>添加考核项目</button><button type="submit">保存方案</button></div>
      </form>
      <div id="grade-plan-message" data-grade-saved role="status" aria-live="polite">${escapeHtml(message)}</div>
      <section class="grade-result" aria-labelledby="grade-result-title">
        <h3 id="grade-result-title">目标试算</h3>
        <p class="grade-result-status" data-grade-status role="status" aria-live="polite">等待完整的权重与成绩。</p>
        <div class="grade-result-summary" data-grade-summary></div>
        <ul class="grade-contributions" data-grade-items></ul>
      </section>
    </div>`
    updateResult()
  }

  const form = () => root.querySelector<HTMLFormElement>('#grade-plan-form')
  const message = (value: string, error = false) => {
    const target = root.querySelector<HTMLElement>('[data-grade-saved]')
    if (!target) return
    target.textContent = value
    target.classList.toggle('grade-error', error)
  }
  const readForm = (): { course: string; target: number; components: GradeComponent[] } => {
    const currentForm = form()
    if (!currentForm) throw new Error('成绩方案尚未打开。')
    const course = currentForm.elements.namedItem('course-name') as HTMLInputElement
    const target = currentForm.elements.namedItem('target-score') as HTMLInputElement
    const components = [...root.querySelectorAll<HTMLElement>('[data-grade-component]')].map((row) => {
      const name = row.querySelector<HTMLInputElement>('[name="component-name"]')!
      const weight = row.querySelector<HTMLInputElement>('[name="component-weight"]')!
      const pending = row.querySelector<HTMLInputElement>('[name="component-pending"]')!
      const score = row.querySelector<HTMLInputElement>('[name="component-score"]')!
      if (!pending.checked && score.value.trim() === '') {
        throw new Error(`${name.value.trim() || '该考核项目'} 尚未录入成绩，请勾选“未出分”或输入成绩。`)
      }
      return {
        id: row.dataset.gradeComponent ?? newComponentId(),
        name: name.value.trim(),
        weight: Number(weight.value),
        score: pending.checked || score.value.trim() === '' ? null : Number(score.value),
      }
    })
    return { course: course.value.trim(), target: Number(target.value), components }
  }
  const updateResult = () => {
    const statusTarget = root.querySelector<HTMLElement>('[data-grade-status]')
    const summary = root.querySelector<HTMLElement>('[data-grade-summary]')
    const itemsTarget = root.querySelector<HTMLElement>('[data-grade-items]')
    if (!statusTarget || !summary || !itemsTarget) return
    try {
      const plan = readForm()
      if (!plan.course) throw new Error('请填写课程名称。')
      if (!Number.isFinite(plan.target) || plan.target < 0 || plan.target > 100) throw new Error('目标总评需在 0 到 100 分之间。')
      if (!plan.components.length) throw new Error('请至少添加一项考核项目。')
      for (const component of plan.components) {
        if (!component.name) throw new Error('请填写每项考核的名称。')
        if (!Number.isFinite(component.weight) || component.weight < 0 || component.weight > 100) throw new Error(`${component.name} 的权重需在 0 到 100% 之间。`)
        if (component.score !== null && (!Number.isFinite(component.score) || component.score < 0 || component.score > 100)) throw new Error(`${component.name} 的成绩需在 0 到 100 分之间。`)
      }
      const totalWeight = plan.components.reduce((total, component) => total + component.weight, 0)
      if (Math.abs(totalWeight - 100) > 1e-7) throw new Error(`当前权重合计 ${showNumber(totalWeight)}%，请调整至 100% 后查看试算。`)
      const result = calculateGradePlan(plan.components, plan.target)
      renderResult(result)
    } catch (error) {
      statusTarget.textContent = error instanceof Error ? error.message : '请检查课程成绩信息。'
      statusTarget.dataset.gradeStatus = 'invalid'
      statusTarget.classList.add('grade-error')
      summary.textContent = ''
      itemsTarget.replaceChildren()
    }
  }
  const renderResult = (result: GradePlanResult) => {
    const statusTarget = root.querySelector<HTMLElement>('[data-grade-status]')!
    const summary = root.querySelector<HTMLElement>('[data-grade-summary]')!
    const itemsTarget = root.querySelector<HTMLElement>('[data-grade-items]')!
    statusTarget.textContent = result.statusText
    statusTarget.dataset.gradeStatus = result.status
    statusTarget.classList.remove('grade-error')
    if (result.status === 'achieved') {
      summary.textContent = `当前已计入 ${showNumber(result.currentWeightedScore)} 分，目标为 ${showNumber(result.targetScore)} 分。`
    } else if (result.status === 'unreachable') {
      summary.textContent = `当前已计入 ${showNumber(result.currentWeightedScore)} 分，剩余权重 ${showNumber(result.remainingWeight)}%。按百分制，即使剩余项目均为 100 分也无法达到目标。`
    } else if (result.neededAverage === null) {
      summary.textContent = `当前已计入 ${showNumber(result.currentWeightedScore)} 分；没有剩余权重可计入。`
    } else {
      summary.innerHTML = `当前已计入 ${showNumber(result.currentWeightedScore)} 分；剩余考核需平均取得 <strong data-grade-needed-average>${showNumber(result.neededAverage!)} 分</strong>。`
    }
    itemsTarget.innerHTML = result.items.map((item) => `<li data-grade-contribution="${escapeHtml(item.name)}">
      <strong>${escapeHtml(item.name)}</strong><span>${showNumber(item.weight)}% · ${item.isPending ? '未出分' : `已录入 ${showNumber(item.score!)} 分`}</span>
      <span>${item.isPending ? `尚未计入；满分时贡献 ${showNumber(item.maximumContribution)} 分` : `计入 ${showNumber(item.contribution!)} 分`}</span>
    </li>`).join('')
  }
  const refresh = (course = '') => {
    const chosen = course.trim()
    const saved = chosen ? loadGradePlan(studentId(), chosen) : null
    if (saved) renderForm(chosen, saved.components, saved.targetScore, '已从此浏览器恢复本学号的课程方案。')
    else renderForm(chosen, defaultComponents(), 86, chosen ? '尚未保存方案；示例权重为平时分 40%、期末考试 60%，可按课程大纲修改。' : '请填写课程名称，并按课程大纲调整示例权重。')
  }
  const refreshHome = () => {
    const home = document.querySelector<HTMLElement>('#home-grade-plans')
    if (!home) return
    const plans = listGradePlans(studentId())
    home.innerHTML = `<div class="home-grade-heading"><div><h2>课程成绩目标</h2><p>查看本地保存的课程成绩试算。</p></div><button type="button" class="secondary" data-open-grade-planner>打开成绩目标</button></div>${plans.length
      ? `<div class="home-grade-list">${plans.map((plan) => `<article data-home-grade-plan>
        <strong>${escapeHtml(plan.courseId)}</strong>
        <span>${plan.result ? `${escapeHtml(plan.result.statusText)} · 当前 ${showNumber(plan.result.currentWeightedScore)} 分 / 目标 ${showNumber(plan.result.targetScore)} 分${plan.result.neededAverage === null ? '' : ` · 剩余平均需 ${showNumber(plan.result.neededAverage)} 分`}` : '权重尚未合计为 100%，暂无法试算'}</span>
        <button type="button" class="secondary" data-home-grade-course="${escapeHtml(plan.courseId)}">查看方案</button>
      </article>`).join('')}</div>`
      : '<p class="grade-home-empty">还没有保存的课程成绩方案。</p>'}`
  }
  const openHomeCourse = (event: Event) => {
    const target = event.target
    if (!(target instanceof Element)) return
    const homeCourse = target.closest<HTMLElement>('[data-home-grade-course]')
    if (homeCourse?.dataset.homeGradeCourse) openCourse(homeCourse.dataset.homeGradeCourse)
    else if (target.closest('[data-open-grade-planner]')) openCourse('')
  }

  root.addEventListener('input', (event) => {
    const target = event.target
    if (target instanceof HTMLInputElement && target.name !== 'course-name') updateResult()
  })
  root.addEventListener('change', (event) => {
    const target = event.target
    if (!(target instanceof HTMLInputElement)) return
    if (target.name === 'course-name') {
      const course = target.value.trim()
      const saved = course ? loadGradePlan(studentId(), course) : null
      const next = saved ?? { components: activeComponents, targetScore: activeTarget }
      renderForm(course, next.components, next.targetScore, saved ? '已从此浏览器恢复本学号的课程方案。' : '尚未保存该课程方案；请按课程大纲调整示例权重。')
      onCourseChange(course)
    } else if (target.name === 'component-pending') {
      const score = target.closest<HTMLElement>('[data-grade-component]')?.querySelector<HTMLInputElement>('[name="component-score"]')
      if (score) score.disabled = target.checked
      updateResult()
    }
  })
  root.addEventListener('submit', (event) => {
    const target = event.target
    if (!(target instanceof HTMLFormElement) || target.id !== 'grade-plan-form') return
    event.preventDefault()
    try {
      const plan = readForm()
      if (!plan.course) throw new Error('请填写课程名称。')
      saveGradePlan(studentId(), plan.course, plan.components, plan.target)
      activeComponents = plan.components
      activeTarget = plan.target
      message('方案已保存在此浏览器，并按当前学号与课程分别保存。')
      updateResult()
      refreshHome()
      onCourseChange(plan.course)
    } catch (error) {
      message(error instanceof Error ? error.message : '保存成绩方案失败。', true)
    }
  })
  root.addEventListener('click', (event) => {
    const target = event.target
    if (!(target instanceof Element)) return
    if (target.closest('[data-grade-add]')) {
      try {
        const plan = readForm()
        plan.components.push({ id: newComponentId(), name: '新考核项目', weight: 0, score: null })
        renderForm(plan.course, plan.components, plan.target, '新增项目后请调整所有权重，使合计为 100%。')
      } catch (error) { message(error instanceof Error ? error.message : '无法添加考核项目。', true) }
      return
    }
    const remove = target.closest<HTMLElement>('[data-grade-remove]')
    if (remove) {
      try {
        const plan = readForm()
        plan.components = plan.components.filter((component) => component.id !== remove.dataset.gradeRemove)
        renderForm(plan.course, plan.components, plan.target, '项目已删除，请确认权重合计为 100%。')
      } catch (error) { message(error instanceof Error ? error.message : '无法删除考核项目。', true) }
      return
    }
  })
  document.querySelector<HTMLElement>('#home-grade-plans')?.addEventListener('click', openHomeCourse)
  renderForm('', defaultComponents())
  refreshHome()
  return { refresh, refreshHome }
}
