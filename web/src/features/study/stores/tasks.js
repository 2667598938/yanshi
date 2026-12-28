import { taskDay, taskSnapshot } from '../utils/weeklyPlan'
import { defineStore } from 'pinia'
import { activeAccountId, localAccountScope, uid } from '../../../platform/db'
import { todayKey, dayKey, isDayKey } from '../../../shared/utils/date'
import { writeRecord, patchRecord, enqueueDelete } from '../../../platform/sync/engine'
import { useClockStore } from '../../../shared/stores/clock'

// 学习计划 / 任务清单。任务完成与否是"真学会"的指标之一，与时长并列。
export const useTasksStore = defineStore('tasks', {
  state: () => ({ list: [], loaded: false }),
  getters: {
    sorted: (s) =>
      [...s.list].sort(
        (a, b) =>
          (taskDay(a) || '9999').localeCompare(taskDay(b) || '9999') || a.createdAt - b.createdAt,
      ),
    open: (s) => s.list.filter((t) => !t.done),
    // 今日到期 + 已逾期（未完成）
    dueToday() {
      const t = useClockStore().today
      return this.open
        .filter((x) => taskDay(x) && taskDay(x) <= t)
        .sort((a, b) => (a.dueDate || '').localeCompare(b.dueDate || ''))
    },
    overdueCount() {
      const t = useClockStore().today
      return this.open.filter((x) => taskDay(x) && taskDay(x) < t).length
    },
    // 排期决定执行日；未排期时按截止日显示。
    todayAll() {
      const t = useClockStore().today
      return this.sorted.filter((x) => taskDay(x) === t)
    },
  },
  actions: {
    async load() {
      const scope = localAccountScope()
      if (this.loaded) return
      const rows = await scope.db.tasks.toArray()
      if (!scope.isCurrent()) return
      this.list = rows
      this.loaded = true
    },
    async add(payload) {
      const scope = localAccountScope()
      const guest = activeAccountId() === null
      const title = (payload.title || '').trim()
      if (!title) return null
      const initialDay = payload.scheduledDay || ''
      if (initialDay && !isDayKey(initialDay)) throw new Error('请选择有效的排期日期')
      const item = {
        id: uid('task_'),
        title,
        ...(guest ? { source: 'guest_local' } : {}),
        subjectId: payload.subjectId || 'other',
        phase: payload.phase || 'custom',
        ...(payload.dayPeriod ? { dayPeriod: payload.dayPeriod } : {}),
        acceptCriteria: payload.acceptCriteria || '',
        dueDate: payload.dueDate ?? todayKey(),
        ...(initialDay ? { scheduledDay: initialDay, originalScheduledDay: initialDay } : {}),
        estimatedMin: Math.max(0, Math.min(1440, Math.trunc(Number(payload.estimatedMin) || 0))),
        done: 0,
        doneAt: null,
        createdAt: Date.now(),
      }
      if (guest) await scope.db.tasks.add(item)
      else await writeRecord('tasks', item, { create: true })
      scope.assertCurrent()
      this.list.push(item)
      return item
    },
    async addWeeklyPlan(items, snapshot, today) {
      const scope = localAccountScope()
      if (activeAccountId() === null || !items.length || items.length > 21)
        throw new Error('请登录并选择要添加的计划')
      const { tasks, sessions, outbox, syncMeta } = scope.db
      const added = await scope.db.transaction('rw', [tasks, sessions, outbox, syncMeta], async () => {
        const [live, history] = await Promise.all([tasks.toArray(), sessions.toArray()])
        scope.assertCurrent()
        if (today !== todayKey() || taskSnapshot(live, history, today) !== snapshot) {
          throw new Error('日期、任务或专注时长已变化，请刷新后重新预览')
        }
        const rows = []
        for (const item of items) {
          scope.assertCurrent()
          if (
            !isDayKey(item.scheduledDay) ||
            item.scheduledDay < today ||
            [...live, ...rows].some(
              (t) => taskDay(t) === item.scheduledDay && t.subjectId === item.subjectId,
            )
          )
            throw new Error('当天已有同科任务，请重新预览')
          const row = {
            ...item,
            id: uid('task_'),
            weeklyPractice: true,
            originalScheduledDay: item.scheduledDay,
            dueDate: '',
            done: 0,
            doneAt: null,
            createdAt: Date.now(),
          }
          rows.push(await writeRecord('tasks', row, { create: true }))
        }
        scope.assertCurrent()
        return rows
      })
      scope.assertCurrent()
      this.list.push(...added)
    },
    async update(id, patch) {
      const scope = localAccountScope()
      let row
      if (activeAccountId() === null) {
        await scope.db.transaction('rw', scope.db.tasks, async () => {
          const current = await scope.db.tasks.get(id)
          if (!current) return
          const changes = typeof patch === 'function' ? patch(current) : patch
          if (!changes) return
          row = { ...current, ...changes }
          await scope.db.tasks.put(row)
        })
      } else {
        row = await patchRecord('tasks', id, patch)
      }
      scope.assertCurrent()
      const i = this.list.findIndex((x) => x.id === id)
      if (i >= 0 && row) this.list[i] = row
      return row
    },
    async schedule(id, day, previousDay) {
      if (day !== '' && !isDayKey(day)) throw new Error('请选择有效的排期日期')
      const saved = await this.update(id, (current) => {
        const currentDay = current.scheduledDay || ''
        if (current.done || currentDay !== previousDay) {
          throw new Error('任务已更新，请查看最新排期后再试')
        }
        if (day === currentDay) return null
        return {
          scheduledDay: day,
          originalScheduledDay: current.originalScheduledDay || currentDay || day,
        }
      })
      if (!saved && day !== previousDay) throw new Error('找不到任务，请刷新后再试')
      return saved
    },
    async toggle(id) {
      const t = this.list.find((x) => x.id === id)
      if (!t) throw new Error('任务已移除，请刷新后核对')
      const at = Date.now()
      const fields = ['createdAt', 'title', 'subjectId', 'acceptCriteria', 'done', 'doneAt']
      const expected = fields.map((key) => t[key])
      const saved = await this.update(id, (current) => {
        if (fields.some((key, index) => current[key] !== expected[index]))
          throw new Error('任务或完成标准已变化，请刷新后核对')
        return current.done ? { done: 0, doneAt: null } : { done: 1, doneAt: at }
      })
      if (!saved) throw new Error('任务已移除，请刷新后核对')
    },
    async remove(id) {
      const scope = localAccountScope()
      if (activeAccountId() === null) await scope.db.tasks.delete(id)
      else await enqueueDelete('tasks', id)
      scope.assertCurrent()
      this.list = this.list.filter((x) => x.id !== id)
    },
    // 某日期区间内（按执行日）任务完成率
    rangeRate(startKey, endKey) {
      const rows = this.list.filter(
        (x) => taskDay(x) && taskDay(x) >= startKey && taskDay(x) <= endKey,
      )
      if (!rows.length) return null
      return Math.round((rows.filter((x) => x.done).length / rows.length) * 100)
    },
    // 某区间内完成的任务数（按完成时间）
    doneCountBetween(startKey, endKey) {
      return this.list
        .filter((x) => x.done && x.doneAt)
        .filter((x) => {
          const k = dayKey(new Date(x.doneAt))
          return k >= startKey && k <= endKey
        }).length
    },
  },
})
