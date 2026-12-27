import { defineStore } from 'pinia'
import { db, localAccountScope, uid } from '../../../platform/db'
import { clockNow } from '../../../shared/utils/clock'
import { todayKey } from '../../../shared/utils/date'
import { REVIEW_INTERVALS } from '../data/subjects'
import { enqueueRecord, enqueueDelete } from '../../../platform/sync/engine'
import { toPlain } from '../../../shared/utils/plain'
import { useClockStore } from '../../../shared/stores/clock'

// 错题本：图片以 Blob 存 IndexedDB；艾宾浩斯 8 节点（5min → 15d）
const OLD_TO_NEW_STAGE = [3, 4, 5, 6, 7, 7]

function occurrence(row) {
  const policy = row.reviewPolicy
  return [
    row.stage,
    row.nextReviewAt,
    row._rev,
    row.updatedAt,
    policy?.kind,
    policy?.version,
    policy?.cycle,
    JSON.stringify(policy?.minutes),
  ]
}

function scheduleAt(stage, base = Math.floor(clockNow())) {
  return base + REVIEW_INTERVALS[Math.min(stage, REVIEW_INTERVALS.length - 1)] * 60000
}

// 旧版按「天」+ 日期字符串存复习计划。常规读取不占写锁。
async function loadRows(scope) {
  const { mistakes, outbox, syncMeta } = scope.db
  const rows = await mistakes.toArray()
  if (!scope.isCurrent() || !rows.some((row) => typeof row.nextReviewAt === 'string')) return rows

  return scope.db.transaction('rw', mistakes, outbox, syncMeta, async () => {
    // 等待写锁时其他页面可能已复习、迁移或删除错题。
    const current = await mistakes.toArray()
    for (const row of current) {
      if (typeof row.nextReviewAt !== 'string') continue
      scope.assertCurrent()
      const dueMs = new Date(`${row.nextReviewAt}T00:00:00+08:00`).getTime()
      row.stage = row.mastered
        ? REVIEW_INTERVALS.length
        : OLD_TO_NEW_STAGE[Math.min(Math.max(row.stage || 0, 0), 5)]
      row.nextReviewAt = row.mastered
        ? null
        : Number.isFinite(dueMs)
          ? dueMs
          : Math.floor(clockNow())
      await mistakes.put(row)
      scope.assertCurrent()
      await enqueueRecord('mistakes', row)
    }
    scope.assertCurrent()
    return current
  })
}

export const useMistakesStore = defineStore('mistakes', {
  state: () => ({ list: [], loaded: false }),
  getters: {
    sorted: (s) => [...s.list].sort((a, b) => b.createdAt - a.createdAt),
    // 今日待复习（含已逾期）
    dueReview() {
      const now = useClockStore().now
      return this.sorted
        .filter((x) => !x.mastered && !x.reviewPaused && x.nextReviewAt && x.nextReviewAt <= now)
        .sort((a, b) => a.nextReviewAt - b.nextReviewAt)
    },
    // 仍在复习周期内（未掌握）
    active: (s) => s.list.filter((x) => !x.mastered),
    // 按来源日期聚合（用于点击热力格子看当天错题）
    byDate: (s) => {
      const m = {}
      for (const x of s.list) {
        const k = x.sourceDate
        if (!m[k]) m[k] = []
        m[k].push(x)
      }
      return m
    },
  },
  actions: {
    async load(force = false) {
      const scope = localAccountScope()
      if (this.loaded && !force) return
      const rows = await loadRows(scope)
      if (!scope.isCurrent()) return
      this.list = rows
      this.loaded = true
    },
    async add(payload) {
      const scope = localAccountScope()
      const item = toPlain({
        id: uid('mk_'),
        subjectId: payload.subjectId || 'other',
        chapter: payload.chapter || '',
        reason: payload.reason || 'other',
        tags: payload.tags || [],
        content: payload.content || '',
        idea: payload.idea || '',
        analysis: payload.analysis || '',
        images: payload.images || [],
        answerImages: payload.answerImages || [],
        sessionId: payload.sessionId || null,
        sourceDate: payload.sourceDate || todayKey(),
        stage: 0,
        mastered: 0,
        nextReviewAt: scheduleAt(0),
        history: [],
        createdAt: Date.now(),
        updatedAt: Date.now(),
      })
      await db.transaction('rw', db.mistakes, db.outbox, db.syncMeta, async () => {
        await db.mistakes.add(item)
        await enqueueRecord('mistakes', item)
      })
      scope.assertCurrent()
      this.list.push(item)
      return item
    },
    async update(id, patch) {
      const scope = localAccountScope()
      const changes = toPlain({ ...patch, updatedAt: Date.now() })
      await db.transaction('rw', db.mistakes, db.outbox, db.syncMeta, async () => {
        await db.mistakes.update(id, changes)
        const row = await db.mistakes.get(id)
        if (row) await enqueueRecord('mistakes', row)
      })
      scope.assertCurrent()
      const i = this.list.findIndex((x) => x.id === id)
      if (i >= 0) {
        this.list[i] = { ...this.list[i], ...changes }
      }
    },
    async remove(id) {
      const scope = localAccountScope()
      await enqueueDelete('mistakes', id)
      scope.assertCurrent()
      this.list = this.list.filter((x) => x.id !== id)
    },
    // 复习：记住进入下一节点；需巩固回退上一节点（不再重置到 0）
    async review(id, remembered = true, displayed = null) {
      const scope = localAccountScope()
      const m = displayed || this.list.find((x) => x.id === id)
      if (!m || m.id !== id) return { advanced: false, reason: 'missing' }
      const now = Math.floor(clockNow())
      // Bind confirmation to the occurrence shown, then derive the write and
      // its sync draft from the same durable snapshot, never from a stale tab.
      const expected = occurrence(m)
      let saved
      let reason = 'missing'
      await scope.db.transaction(
        'rw',
        scope.db.mistakes,
        scope.db.outbox,
        scope.db.syncMeta,
        async () => {
          scope.assertCurrent()
          saved = await scope.db.mistakes.get(id)
          if (!saved) return
          if (saved.reviewPaused) {
            reason = 'changed'
            return
          }
          if (saved.mastered) {
            reason = 'completed'
            return
          }
          if (occurrence(saved).some((v, i) => v !== expected[i])) {
            reason = 'changed'
            return
          }
          if (
            !Number.isSafeInteger(saved.nextReviewAt) ||
            saved.nextReviewAt <= 0 ||
            saved.nextReviewAt > now
          ) {
            reason = 'not_due'
            return
          }
          const fromStage = saved.stage || 0
          const stage = remembered ? fromStage + 1 : Math.max(0, fromStage - 1)
          const minutes = saved.reviewPolicy?.minutes || REVIEW_INTERVALS
          const mastered = Number(stage >= minutes.length)
          saved = {
            ...saved,
            stage,
            mastered,
            nextReviewAt: mastered ? null : now + minutes[stage] * 60000,
            history: [
              ...(saved.history || []),
              {
                date: todayKey(),
                remembered,
                at: now,
                fromStage,
                intervalMinutes: minutes[fromStage],
                ...(saved.reviewPolicy ? { cycle: saved.reviewPolicy.cycle } : {}),
              },
            ],
            updatedAt: now,
          }
          await scope.db.mistakes.put(saved)
          scope.assertCurrent()
          await enqueueRecord('mistakes', saved)
          reason = 'advanced'
        },
      )
      scope.assertCurrent()
      const index = this.list.findIndex((row) => row.id === id)
      if (index >= 0) {
        if (saved) this.list[index] = saved
        else this.list.splice(index, 1)
      }
      return { advanced: reason === 'advanced', reason }
    },
    // 某日期新增错题数（仪表盘用）
    countByDateRange(startKey, endKey) {
      return this.list.filter((x) => {
        const k = x.sourceDate
        return k >= startKey && k <= endKey
      }).length
    },
    totalCount() {
      return this.list.length
    },
    unreviewedCount() {
      const now = Math.floor(clockNow())
      return this.list.filter(
        (x) => !x.mastered && !x.reviewPaused && x.nextReviewAt && x.nextReviewAt <= now,
      ).length
    },
  },
})
