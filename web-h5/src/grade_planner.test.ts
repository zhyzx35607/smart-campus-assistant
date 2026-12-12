import { describe, expect, it } from 'vitest'
import {
  calculateGradePlan, listGradePlans, loadGradePlan, saveGradePlan, type GradeComponent,
} from './grade_planner'

class MemoryStorage {
  private data = new Map<string, string>()
  get length(): number { return this.data.size }
  key(index: number): string | null { return Array.from(this.data.keys())[index] ?? null }
  getItem(key: string): string | null { return this.data.get(key) ?? null }
  setItem(key: string, value: string): void { this.data.set(key, value) }
}

const example: GradeComponent[] = [
  { id: 'coursework', name: '平时分', weight: 40, score: 80 },
  { id: 'final', name: '期末考试', weight: 60, score: null },
]

describe('课程目标成绩计算', () => {
  it('计算加权贡献、目标所需平均分，并区分未出分与零分', () => {
    const result = calculateGradePlan(example, 86)
    expect(result).toMatchObject({
      currentWeightedScore: 32, knownWeight: 40, remainingWeight: 60,
      neededAverage: 90, status: 'achievable', statusText: '仍可达到',
    })
    expect(result.items.map(({ isPending, score, contribution }) => ({ isPending, score, contribution })))
      .toEqual([
        { isPending: false, score: 80, contribution: 32 },
        { isPending: true, score: null, contribution: null },
      ])
    expect(calculateGradePlan([{ ...example[0], score: 0 }, example[1]], 86).items[0])
      .toMatchObject({ isPending: false, score: 0, contribution: 0 })
    expect(calculateGradePlan([{ ...example[0], score: 0 }, { ...example[1], score: 0 }], 1).status)
      .toBe('unreachable')
  })

  it('按课程保存并恢复方案与修改后的目标', () => {
    const storage = new MemoryStorage()
    saveGradePlan('student-1', '课程一', example, 86, storage)
    saveGradePlan('student-1', '课程一', example, 90, storage)
    saveGradePlan('student-2', '课程一', example, 80, storage)
    expect(loadGradePlan('student-1', '课程一', storage)).toEqual({
      courseId: '课程一', components: example, targetScore: 90,
    })
    expect(loadGradePlan('student-2', '课程一', storage)?.targetScore).toBe(80)
    expect(loadGradePlan('student-1', '课程二', storage)).toBeNull()
    expect(listGradePlans('student-1', storage).map(({ courseId, result }) => [courseId, result?.neededAverage]))
      .toEqual([['课程一', 96.6667]])
  })
})
