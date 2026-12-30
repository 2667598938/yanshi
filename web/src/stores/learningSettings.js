import { defineStore } from 'pinia'
import { localSessionScope } from './localSessionScope'
import { writeRecord } from '../sync/engine'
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
  if ([...bulletText].length > 80) throw new Error('寄语最多 80 个字')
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
  for (const [key, [min, max]] of Object.entries(bounds)) {
    const number = Number(value[key])
    if (!Number.isInteger(number) || number < min || number > max)
      throw new Error('请按显示的范围填写整数')
    clean[key] = number
  }
  return clean
}
// Older backups omit majorTrack and planningBudgetMin. Preserve omission on
// the wire so the server can keep the account's existing values.
export function restorePreferences(input) {
  if (
    !input ||
    typeof input !== 'object' ||
    Array.isArray(input) ||
    Object.keys(input).some((key) => !Object.hasOwn(DEFAULT_LEARNING_SETTINGS, key))
  )
    throw new Error('备份中的学习偏好字段无效')
  for (const key of ['focusMin', 'shortBreakMin', 'longBreakMin', 'longBreakEvery']) {
    const raw = input[key]
    if (typeof raw !== 'number' && !(typeof raw === 'string' && /^\d+$/.test(raw)))
      throw new Error('备份中的计时设置必须为整数')
  }
  if (input.planningBudgetMin === null) throw new Error('学习时间预算必须为整数')
  const clean = validateLearningSettings(input)
  for (const key of ['majorTrack', 'planningBudgetMin'])
    if (!Object.hasOwn(input, key)) delete clean[key]
  return clean
}

// This projection is only used for display or after an explicit confirmation.
// Never rewrite a rejected outbox record while loading an account.
export function preferenceRepairPlan(input) {
  const value = {}
  const changes = []
  for (const [key, raw] of Object.entries(input ?? {})) {
    if (!Object.hasOwn(DEFAULT_LEARNING_SETTINGS, key)) {
      changes.push({ key, removed: true })
      continue
    }
    try {
      value[key] = validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, [key]: raw })[key]
    } catch {
      value[key] = DEFAULT_LEARNING_SETTINGS[key]
    }
    if (raw !== value[key]) changes.push({ key, raw, next: value[key] })
  }
  return { value, changes }
}

export const useLearningSettingsStore = defineStore('learningSettings', {
  state: () => ({ value: { ...DEFAULT_LEARNING_SETTINGS }, loaded: false }),
  actions: {
    async load(force = false) {
      const scope = localSessionScope()
      if ((this.loaded && !force) || !scope.current()) return
      const row = await scope.db.kv.get('learning-settings')
      if (!scope.current()) return
      this.value = { ...DEFAULT_LEARNING_SETTINGS, ...preferenceRepairPlan(row?.value).value }
      this.loaded = true
    },
    async save(value) {
      const scope = localSessionScope()
      scope.assertWritable()
      const { kv, outbox, syncMeta } = scope.db
      const saved = await scope.db.transaction('rw', kv, outbox, syncMeta, async () => {
        const old = await kv.get('learning-settings')
        const pending = await outbox.where('recordId').equals('learning-settings').toArray()
        scope.assertWritable()
        if (pending.some((item) => item.preferencesIssue))
          throw new Error('请先在数据页核对待修正的学习偏好')
        const clean = validateLearningSettings({
          ...DEFAULT_LEARNING_SETTINGS,
          ...old?.value,
          ...value,
        })
        const row = await writeRecord('kv', {
          key: 'learning-settings',
          id: 'learning-settings',
          syncType: 'preferences',
          value: clean,
          _rev: old?._rev || 0,
          updatedAt: Date.now(),
        })
        scope.assertWritable()
        return row
      })
      scope.assertWritable()
      this.value = saved.value
    },
  },
})
