import { defineStore } from 'pinia'
import { localAccountScope } from '../db'
import { writeRecord } from '../sync/engine'
import { useAuthStore } from './auth'
import { useAppStore } from './app'
import { EXAM_DATE } from '../data/schools'
import { parseGoalMinutes } from '../composables/useStudyGoal'
import { checkProfile, profileLabels } from '../utils/profileValidation'

const FIELDS = Object.keys(profileLabels)
export const useProfileStore = defineStore('profile', {
  state: () => ({ value: {}, loaded: false }),
  actions: {
    async load(force = false) {
      const scope = localAccountScope()
      if (this.loaded && !force) return
      const auth = useAuthStore()
      const owner = auth.user?.id
      const row = await scope.db.kv.get('profile')
      if (!scope.isCurrent() || auth.user?.id !== owner) return
      const base = Object.fromEntries(
        FIELDS.filter((field) => auth.user?.[field] !== undefined).map((field) => [
          field,
          auth.user[field],
        ]),
      )
      // A stale local rest day cannot authorize another zero-minute import.
      // Preserve the original body in kv and the outbox until explicitly repaired.
      const local = checkProfile(row?.value || {}).value
      if (local.daily_goal_min === 0 && parseGoalMinutes(base.daily_goal_min) !== 0)
        delete local.daily_goal_min
      this.value = { ...base, ...local }
      if (auth.user && auth.setUser) auth.setUser({ ...auth.user, ...this.value })
      const app = useAppStore()
      app.$patch({
        nickname: this.value.nickname || '追梦人',
        dreamSchool: this.value.target_school || '',
        dailyGoalMin: this.value.daily_goal_min ?? null,
        notifyEnabled: !!this.value.notify_enabled,
        examDate: this.value.exam_date || EXAM_DATE,
      })
      app.persist()
      this.loaded = true
    },
    async save(patch) {
      const scope = localAccountScope()
      const auth = useAuthStore()
      const owner = auth.user?.id
      if (!auth.user) throw new Error('请先登录')
      const checked = checkProfile(patch)
      if (Object.keys(checked.errors).length) throw new Error(Object.values(checked.errors)[0])
      if (checked.value.daily_goal_min === 0 && parseGoalMinutes(auth.user.daily_goal_min) !== 0)
        throw new Error('每日专注目标应为1–1440分钟')
      // 多窗口可能同时编辑不同字段，读取最新资料、合并和入队须同属一个写事务。
      const { kv, outbox, syncMeta } = scope.db
      await scope.db.transaction('rw', kv, outbox, syncMeta, async () => {
        const old = await kv.get('profile')
        scope.assertCurrent()
        if (auth.user?.id !== owner) throw new Error('账号已切换，请重新操作')
        const value = {
          ...Object.fromEntries(
            FIELDS.filter((key) => auth.user[key] !== undefined).map((key) => [
              key,
              auth.user[key],
            ]),
          ),
          ...Object.fromEntries(
            Object.entries(old?.value || {}).filter(([key]) => FIELDS.includes(key)),
          ),
          ...checked.value,
        }
        await writeRecord('kv', {
          key: 'profile',
          id: 'profile',
          syncType: 'profile',
          value,
          _rev: old?._rev || 0,
          updatedAt: Date.now(),
        })
        scope.assertCurrent()
        if (auth.user?.id !== owner) throw new Error('账号已切换，请重新操作')
      })
      scope.assertCurrent()
      await this.load(true)
    },
  },
})
