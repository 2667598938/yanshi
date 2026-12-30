import { defineStore } from 'pinia'
import { activeAccountId, localAccountScope, uid } from '../db'
import { dayKey, nextStudyMidnight, todayKey } from '../utils/date'
import { clockNow } from '../utils/clock'
import { REVIEW_INTERVALS } from '../data/subjects'
import { enqueueRecord, enqueueDelete } from '../sync/engine'
import { toPlain } from '../utils/plain'
import { useClockStore } from './clock'
import { checkDraft, MistakeDraftConflict } from '../utils/mistakeDraft'
import { legacyMistakePatch } from '../utils/mistakeMigration'

// 错题本：图片以 Blob 存 IndexedDB；艾宾浩斯 8 节点（5min → 15d）

// Some earlier timestamp-based records have no stage field. They entered
// the first round implicitly. Explicit malformed stages remain ineligible.
export function reviewStage(row) {
  return row.stage === undefined ? 0 : row.stage
}

function scheduled(row) {
  const stage = reviewStage(row)
  return (
    !row.mastered &&
    Number.isInteger(stage) &&
    stage >= 0 &&
    stage < REVIEW_INTERVALS.length &&
    Number.isFinite(row.nextReviewAt) &&
    row.nextReviewAt > 0
  )
}

function due(row, now) {
  return scheduled(row) && row.nextReviewAt <= now
}

// Compare the detail the learner actually opened. A sync acknowledgement can
// change _rev alone, and a review changes the schedule without touching updatedAt.
export function mistakeVersion(row) {
  if (!row) return null
  return JSON.stringify([
    row.id,
    row.createdAt,
    row.updatedAt,
    row.subjectId,
    row.chapter,
    row.reason,
    row.tags,
    row.sourceDate,
    row.sessionId,
    row.content,
    row.idea,
    row.analysis,
    row.images,
    row.answerImages,
    row.stage,
    row.mastered,
    row.nextReviewAt,
    row.history,
  ])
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
      const previous = { ...row }
      Object.assign(row, legacyMistakePatch(row))
      await mistakes.put(row)
      scope.assertCurrent()
      await enqueueRecord('mistakes', row, previous)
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
      return this.sorted.filter((x) => due(x, now))
    },
    laterToday() {
      const now = useClockStore().now
      const tomorrow = nextStudyMidnight(now)
      return this.sorted.filter(
        (row) => scheduled(row) && row.nextReviewAt > now && row.nextReviewAt < tomorrow,
      )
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
          // Two offline versions can have the same modification time.
          if (original && original !== mistakeVersion(row)) return { status: 'changed' }
          const value = { ...row, ...changes }
          // Two tabs may save different blobs in the same millisecond.
          if (Number.isSafeInteger(row.updatedAt) && value.updatedAt <= row.updatedAt)
            value.updatedAt = row.updatedAt + 1
          await scope.db.mistakes.put(value)
          scope.assertCurrent()
          await enqueueRecord('mistakes', value, row)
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
    async remove(id, presented) {
      const scope = localAccountScope()
      const { mistakes, outbox, syncMeta } = scope.db
      const item = this.list.find((row) => row.id === id)
      const shown = mistakeVersion(presented || item)
      const result = await scope.db.transaction('rw', mistakes, outbox, syncMeta, async () => {
        scope.assertCurrent()
        if (await syncMeta.get(`conflict:${id}`)) return { status: 'conflict' }
        const current = await mistakes.get(id)
        if (!current) return { status: 'missing' }
        if (mistakeVersion(current) !== shown) return { status: 'changed', row: current }
        scope.assertCurrent()
        // Dexie nests the delete and outbox change under this same write lock.
        await enqueueDelete('mistakes', id)
        scope.assertCurrent()
        return { status: 'deleted' }
      })
      scope.assertCurrent()
      const index = this.list.indexOf(item)
      if (index >= 0) {
        if (result.status === 'changed') this.list[index] = result.row
        if (result.status === 'deleted' || result.status === 'missing') this.list.splice(index, 1)
      }
      return result.status
    },
    // 复习：记住进入下一节点；需巩固回退上一节点（不再重置到 0）
    async review(id, remembered = true, presented) {
      const scope = localAccountScope()
      const { mistakes, outbox, syncMeta } = scope.db
      const item = this.list.find((x) => x.id === id)
      const clock = useClockStore()
      clock.tick()
      const now = Math.floor(clock.now)
      if (!item || !due(item, now)) return { advanced: false }
      // A failed first review stays at stage zero. Stage alone cannot identify
      // the displayed occurrence when a second tab has already rescheduled it.
      const shown = presented || item
      const fromStage = reviewStage(shown)
      const dueAt = shown.nextReviewAt
      // An explicit answer belongs to the displayed copy. A caller without
      // a presentation snapshot reviews the latest row of the same round.
      const version = mistakeVersion(presented)
      const result = await scope.db.transaction('rw', mistakes, outbox, syncMeta, async () => {
        scope.assertCurrent()
        const current = await mistakes.get(id)
        if (!current) return { advanced: false, missing: true }
        if (await syncMeta.get(`conflict:${id}`)) return { advanced: false, conflict: true }
        if (
          !due(current, now) ||
          reviewStage(current) !== fromStage ||
          current.nextReviewAt !== dueAt ||
          (version !== null && mistakeVersion(current) !== version)
        ) {
          return { advanced: false, row: current }
        }
        const stage = remembered ? fromStage + 1 : Math.max(0, fromStage - 1)
        const mastered = Number(stage === REVIEW_INTERVALS.length)
        const history = [
          ...(current.history || []),
          {
            date: dayKey(new Date(now)),
            remembered,
            at: now,
            fromStage,
            intervalMinutes: REVIEW_INTERVALS[fromStage],
          },
        ]
        const row = {
          ...current,
          stage,
          mastered,
          nextReviewAt: mastered ? null : scheduleAt(stage, now),
          history,
        }
        scope.assertCurrent()
        await mistakes.put(row)
        scope.assertCurrent()
        await enqueueRecord('mistakes', row, current)
        scope.assertCurrent()
        return { advanced: true, row }
      })
      scope.assertCurrent()
      // Never bring back a removed record or replace a newer in-memory snapshot.
      if (this.list.includes(item)) {
        if (result.missing) this.list = this.list.filter((x) => x !== item)
        else if (result.row) {
          // A different copy may omit fields that were set on the old one.
          if (!result.advanced) this.list[this.list.indexOf(item)] = result.row
          else Object.assign(item, result.row)
        }
      }
      if (result.conflict) return { advanced: false, conflict: true }
      return { advanced: result.advanced }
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
      const now = clockNow()
      return this.list.filter((x) => due(x, now)).length
    },
  },
})
