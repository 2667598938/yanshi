import { defineStore } from 'pinia'
import { localSessionScope } from './localSessionScope'
import { writeRecord } from '../sync/engine'
import { DEFAULT_LEARNING_SETTINGS, validateLearningSettings } from '../utils/preferenceValidation'
export {
  DEFAULT_LEARNING_SETTINGS,
  validateLearningSettings,
  restorePreferences,
} from '../utils/preferenceValidation'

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
