import { validateExamPlan } from '../utils/weeklyPlan'
import { defineStore } from 'pinia'
import { localAccountScope } from '../../../platform/db'
import { writeRecord } from '../../../platform/sync/engine'
import { DEFAULT_MAJOR_TRACK, MAJOR_TRACKS } from '../data/subjects'

export const DEFAULT_LEARNING_SETTINGS = Object.freeze({
  bulletEnabled: true,
  bulletText: '',
  focusMin: 25,
  shortBreakMin: 5,
  longBreakMin: 15,
  longBreakEvery: 4,
  majorTrack: DEFAULT_MAJOR_TRACK,
  planningBudgetMin: 0,
})
export function validateLearningSettings(value) {
  const bounds = {
    focusMin: [5, 180],
    shortBreakMin: [1, 60],
    longBreakMin: [1, 180],
    longBreakEvery: [1, 8],
  }
  if (value.bulletEnabled !== undefined && typeof value.bulletEnabled !== 'boolean')
    throw new Error('寄语开关必须为布尔值')
  if (value.bulletText !== undefined && typeof value.bulletText !== 'string')
    throw new Error('寄语内容必须是文字')
  const bulletText = String(value.bulletText || '').trim()
  if (bulletText.length > 80) throw new Error('寄语最多 80 个字')
  const majorTrack = value.majorTrack === undefined ? DEFAULT_MAJOR_TRACK : value.majorTrack
  if (typeof majorTrack !== 'string' || !Object.hasOwn(MAJOR_TRACKS, majorTrack))
    throw new Error('请选择有效的专业方向')
  const planningBudgetMin = value.planningBudgetMin ?? DEFAULT_LEARNING_SETTINGS.planningBudgetMin
  if (!Number.isInteger(planningBudgetMin) || planningBudgetMin < 0 || planningBudgetMin > 1440)
    throw new Error('学习时间预算须在 0 到 1440 分钟之间')
  const clean = {
    bulletEnabled: value.bulletEnabled ?? true,
    bulletText,
    majorTrack,
    planningBudgetMin,
  }
  if (value.examPlan !== undefined) clean.examPlan = validateExamPlan(value.examPlan)
  for (const [key, [min, max]] of Object.entries(bounds)) {
    const number = Number(value[key])
    if (!Number.isInteger(number) || number < min || number > max)
      throw new Error('请按显示的范围填写整数')
    clean[key] = number
  }
  return clean
}
export const useLearningSettingsStore = defineStore('learningSettings', {
  state: () => ({ value: { ...DEFAULT_LEARNING_SETTINGS }, loaded: false }),
  actions: {
    async load(force = false) {
      const scope = localAccountScope()
      if (this.loaded && !force) return
      const row = await scope.db.kv.get('learning-settings')
      if (!scope.isCurrent()) return
      this.value = row
        ? validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, ...row.value })
        : { ...DEFAULT_LEARNING_SETTINGS }
      this.loaded = true
    },
    async save(value) {
      const scope = localAccountScope()
      const { kv, outbox, syncMeta } = scope.db
      const saved = await scope.db.transaction('rw', kv, outbox, syncMeta, async () => {
        const old = await kv.get('learning-settings')
        scope.assertCurrent()
        const clean = validateLearningSettings({
          ...DEFAULT_LEARNING_SETTINGS,
          ...old?.value,
          ...value,
        })
        return writeRecord('kv', {
          key: 'learning-settings',
          id: 'learning-settings',
          syncType: 'preferences',
          value: clean,
          _rev: old?._rev || 0,
          updatedAt: Date.now(),
        })
      })
      scope.assertCurrent()
      this.value = saved.value
    },
  },
})
