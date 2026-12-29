import { defineStore } from 'pinia'
import { activeAccountId, db, localAccountScope, uid } from '../db'
import { todayKey } from '../utils/date'
import { REVIEW_INTERVALS } from '../data/subjects'
import { enqueueRecord, enqueueDelete } from '../sync/engine'
import { toPlain } from '../utils/plain'
import { useClockStore } from './clock'
import { checkDraft, MistakeDraftConflict } from '../utils/mistakeDraft'
import { legacyMistakePatch } from '../utils/mistakeMigration'

// 错题本：图片以 Blob 存 IndexedDB；艾宾浩斯 8 节点（5min → 15d）

function scheduleAt(stage, base = Date.now()) {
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
      Object.assign(row, legacyMistakePatch(row))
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
      return this.sorted.filter((x) => !x.mastered && x.nextReviewAt && x.nextReviewAt <= now)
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
    async add(payload, draft) {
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
      const { mistakes, outbox, syncMeta, kv } = scope.db
      await scope.db.transaction(
        'rw',
        [mistakes, outbox, syncMeta, ...(draft ? [kv] : [])],
        async () => {
          scope.assertCurrent()
          if (draft) {
            if (draft.owner !== activeAccountId() || !draft.revision)
              throw new MistakeDraftConflict()
            await checkDraft(kv, draft)
            await kv.delete(draft.key)
          }
          await mistakes.add(item)
          scope.assertCurrent()
          await enqueueRecord('mistakes', item)
          scope.assertCurrent()
        },
      )
      scope.assertCurrent()
      this.list.push(item)
      return item
    },
    async update(id, patch, original) {
      const scope = localAccountScope()
      const changes = toPlain({ ...patch, updatedAt: Date.now() })
      const saved = await scope.db.transaction(
        'rw',
        scope.db.mistakes,
        scope.db.outbox,
        scope.db.syncMeta,
        async () => {
          scope.assertCurrent()
          const row = await scope.db.mistakes.get(id)
          if (!row) return { status: 'missing' }
          // Don't overwrite an edit received while the user was choosing photos.
          if (original && original.updatedAt !== row.updatedAt) return { status: 'changed' }
          const value = { ...row, ...changes }
          await scope.db.mistakes.put(value)
          scope.assertCurrent()
          await enqueueRecord('mistakes', value)
          scope.assertCurrent()
          return { status: 'saved', value }
        },
      )
      scope.assertCurrent()
      if (saved.status !== 'saved') return saved.status
      const i = this.list.findIndex((x) => x.id === id)
      if (i >= 0) this.list[i] = saved.value
      return saved.status
    },
    async remove(id) {
      const scope = localAccountScope()
      await enqueueDelete('mistakes', id)
      scope.assertCurrent()
      this.list = this.list.filter((x) => x.id !== id)
    },
    // 复习：记住进入下一节点；需巩固回退上一节点（不再重置到 0）
    async review(id, remembered = true) {
      const scope = localAccountScope()
      const m = this.list.find((x) => x.id === id)
      if (!m) return
      const now = Date.now()
      // A due review advances at most once. Free practice remains available in
      // the detail view; it cannot compress spaced repetition into eight taps.
      if (m.mastered || (m.nextReviewAt && m.nextReviewAt > now)) return { advanced: false }
      let stage = m.stage || 0
      let mastered = 0
      let nextReviewAt
      if (remembered) {
        stage = stage + 1
        if (stage >= REVIEW_INTERVALS.length) {
          mastered = 1
          nextReviewAt = null
        } else {
          nextReviewAt = scheduleAt(stage, now)
        }
      } else {
        stage = Math.max(0, stage - 1)
        nextReviewAt = scheduleAt(stage, now)
      }
      const fromStage = m.stage
      const saved = await db.transaction('rw', db.mistakes, db.outbox, db.syncMeta, async () => {
        const current = await db.mistakes.get(id)
        if (!current || current.mastered || (current.nextReviewAt && current.nextReviewAt > now))
          return
        if (current.stage !== fromStage) return
        const history = [
          ...(current.history || []),
          {
            date: todayKey(),
            remembered,
            at: now,
            fromStage,
            intervalMinutes: REVIEW_INTERVALS[fromStage],
          },
        ]
        const row = { ...current, stage, mastered, nextReviewAt, history }
        await db.mistakes.put(row)
        await enqueueRecord('mistakes', row)
        return row
      })
      scope.assertCurrent()
      if (saved) Object.assign(m, saved)
      return { advanced: !!saved }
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
      const now = Date.now()
      return this.list.filter((x) => !x.mastered && x.nextReviewAt && x.nextReviewAt <= now).length
    },
  },
})
