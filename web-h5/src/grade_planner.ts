export interface GradeComponent {
  id: string
  name: string
  weight: number
  /** null means the result has not been published; zero is a recorded score. */
  score: number | null
}

export type GradeStatus = 'achieved' | 'achievable' | 'unreachable'

export interface GradePlanResult {
  targetScore: number
  currentWeightedScore: number
  knownWeight: number
  remainingWeight: number
  neededAverage: number | null
  status: GradeStatus
  statusText: string
  items: Array<GradeComponent & {
    isPending: boolean
    contribution: number | null
    maximumContribution: number
  }>
}

export interface SavedGradePlan {
  courseId: string
  components: GradeComponent[]
  targetScore: number
}

export interface ListedGradePlan extends SavedGradePlan {
  result: GradePlanResult | null
}

type GradeStorage = Pick<Storage, 'getItem' | 'setItem' | 'key' | 'length'>

const storagePrefix = 'nebula-grade-plan-v1:'
const tolerance = 1e-7

/** Calculate each known contribution and the average needed across ungraded work. */
export function calculateGradePlan(
  components: GradeComponent[], targetScore: number,
): GradePlanResult {
  const target = validScore(targetScore, '目标总评')
  const normalized = normalizeComponents(components)
  const totalWeight = normalized.reduce((sum, item) => sum + item.weight, 0)
  if (Math.abs(totalWeight - 100) > tolerance) {
    throw new Error(`成绩权重合计为 ${formatNumber(totalWeight)}%，请调整至 100%。`)
  }

  let currentWeightedScore = 0
  let knownWeight = 0
  let remainingWeight = 0
  const items = normalized.map((item) => {
    const score = item.score
    const isPending = score === null
    let contribution: number | null = null
    if (score !== null) contribution = score * item.weight / 100
    if (isPending) remainingWeight += item.weight
    else if (contribution !== null) {
      knownWeight += item.weight
      currentWeightedScore += contribution
    }
    return {
      ...item,
      isPending,
      contribution: contribution === null ? null : round(contribution),
      maximumContribution: round(item.weight),
    }
  })

  const shortfall = Math.max(0, target - currentWeightedScore)
  const status: GradeStatus = currentWeightedScore >= target - tolerance
    ? 'achieved'
    : target > currentWeightedScore + remainingWeight + tolerance
      ? 'unreachable'
      : 'achievable'
  const neededAverage = remainingWeight === 0 ? null : shortfall * 100 / remainingWeight
  const statusText = {
    achieved: '已达到',
    achievable: '仍可达到',
    unreachable: '无法达到',
  }[status]

  return {
    targetScore: round(target),
    currentWeightedScore: round(currentWeightedScore),
    knownWeight: round(knownWeight),
    remainingWeight: round(remainingWeight),
    neededAverage: neededAverage === null ? null : round(neededAverage),
    status,
    statusText,
    items,
  }
}

/** Save one student's editable course plan in localStorage. courseId is the course name. */
export function saveGradePlan(
  studentId: string,
  courseId: string,
  components: GradeComponent[],
  targetScore: number,
  storage: GradeStorage = window.localStorage,
): SavedGradePlan {
  const studentKey = studentId.trim()
  const courseKey = courseId.trim()
  if (!studentKey || !courseKey) throw new Error('学生和课程标识不能为空。')
  const plan = {
    courseId: courseKey,
    components: normalizeComponents(components),
    targetScore: validScore(targetScore, '目标总评'),
  }
  storage.setItem(storageKey(studentKey, courseKey), JSON.stringify(plan))
  return plan
}

/** Restore one student's course plan; absent or invalid data starts a new plan. */
export function loadGradePlan(
  studentId: string,
  courseId: string,
  storage: GradeStorage = window.localStorage,
): SavedGradePlan | null {
  const studentKey = studentId.trim()
  const courseKey = courseId.trim()
  if (!studentKey || !courseKey) return null
  const raw = storage.getItem(storageKey(studentKey, courseKey))
  if (!raw) return null
  try {
    const saved = JSON.parse(raw) as Partial<SavedGradePlan>
    if (!Array.isArray(saved.components) || typeof saved.targetScore !== 'number') return null
    return {
      courseId: typeof saved.courseId === 'string' ? saved.courseId : courseKey,
      components: normalizeComponents(saved.components),
      targetScore: validScore(saved.targetScore, '目标总评'),
    }
  } catch {
    return null
  }
}

/** List a student's saved courses and include a result when the weights total 100%. */
export function listGradePlans(
  studentId: string,
  storage: GradeStorage = window.localStorage,
): ListedGradePlan[] {
  const studentKey = studentId.trim()
  if (!studentKey) return []
  const prefix = `${storagePrefix}${encodeURIComponent(studentKey)}:`
  const plans: ListedGradePlan[] = []
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index)
    if (!key?.startsWith(prefix)) continue
    const courseId = decodeURIComponent(key.slice(prefix.length))
    const plan = loadGradePlan(studentKey, courseId, storage)
    if (!plan) continue
    let result: GradePlanResult | null = null
    try {
      result = calculateGradePlan(plan.components, plan.targetScore)
    } catch {
      // Saved partial edits remain available in the course editor.
    }
    plans.push({ ...plan, result })
  }
  return plans
}

function normalizeComponents(components: GradeComponent[]): GradeComponent[] {
  if (!Array.isArray(components) || components.length === 0) {
    throw new Error('请至少添加一项成绩组成。')
  }
  const ids = new Set<string>()
  return components.map((component, index) => {
    const id = typeof component?.id === 'string' ? component.id.trim() : ''
    const name = typeof component?.name === 'string' ? component.name.trim() : ''
    if (!id || ids.has(id)) throw new Error(`第 ${index + 1} 项标识无效或重复。`)
    if (!name) throw new Error(`第 ${index + 1} 项需要填写名称。`)
    ids.add(id)
    const weight = validNumber(component.weight, `${name} 的权重`)
    if (weight < 0 || weight > 100) throw new Error(`${name} 的权重必须在 0 到 100 之间。`)
    const score = component.score === null ? null : validScore(component.score, `${name} 的成绩`)
    return { id, name, weight, score }
  })
}

function validScore(value: number, label: string): number {
  const score = validNumber(value, label)
  if (score < 0 || score > 100) throw new Error(`${label} 必须在 0 到 100 之间。`)
  return score
}

function validNumber(value: number, label: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new Error(`${label} 必须是有效数字。`)
  return value
}

function round(value: number): number {
  return Math.round((value + Number.EPSILON) * 10_000) / 10_000
}

function formatNumber(value: number): string {
  return String(round(value))
}

function storageKey(studentId: string, courseId: string): string {
  return `${storagePrefix}${encodeURIComponent(studentId)}:${encodeURIComponent(courseId)}`
}
