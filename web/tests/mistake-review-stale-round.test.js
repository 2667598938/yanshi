import { expect, it } from 'vitest'
import { activateAccount, db } from '../src/platform/db'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { enqueueRecord } from '../src/platform/sync/engine'

it('滞后标签页不能确认已变更的轮次，也不能替换现有同步草稿；刷新后可确认一次', async () => {
  await activateAccount(712)
  const store = useMistakesStore()
  const row = await store.add({ content: '初稿' })
  const past = Date.now() - 600000
  await store.update(row.id, { nextReviewAt: past })
  const current = {
    ...(await db.mistakes.get(row.id)),
    content: '已订正',
    nextReviewAt: past + 1000,
    _rev: 8,
    history: [{ at: past - 5000, remembered: false }],
  }
  await db.transaction('rw', db.mistakes, db.outbox, db.syncMeta, async () => {
    await db.mistakes.put(current)
    await enqueueRecord('mistakes', current)
  })
  const queued = () => db.outbox.where('recordId').equals(row.id).first()
  const prior = await queued()
  expect((await store.review(row.id, true)).advanced).toBe(false)
  expect(await queued()).toEqual(prior)
  expect(await db.mistakes.get(row.id)).toEqual(current)
  expect(store.list[0]).toMatchObject(current)
  expect((await store.review(row.id, true)).advanced).toBe(true)
  expect((await store.review(row.id, true)).advanced).toBe(false)
  const saved = await db.mistakes.get(row.id)
  expect(saved.history).toHaveLength(2)
  expect(saved.history[0]).toEqual(current.history[0])
  expect(await queued()).toMatchObject({
    expectedRevision: 8,
    record: { content: '已订正', history: saved.history, stage: 1 },
  })
})

it('缺失、已完成与未到期分别返回事实，不写复习记录', async () => {
  await activateAccount(713)
  const store = useMistakesStore()
  expect(await store.review('absent')).toEqual({ advanced: false, reason: 'missing' })
  const row = await store.add({ content: '未到期' })
  expect(await store.review(row.id)).toEqual({ advanced: false, reason: 'not_due' })
  await db.mistakes.update(row.id, { mastered: 1, nextReviewAt: null })
  expect(await store.review(row.id)).toEqual({ advanced: false, reason: 'completed' })
  expect((await db.mistakes.get(row.id)).history).toEqual([])
})

it('未排期的错题不能结算，显示的策略版本和周期须与持久记录一致', async () => {
  await activateAccount(714)
  const store = useMistakesStore()
  const row = await store.add({ content: '策略已切换' })
  await store.update(row.id, { nextReviewAt: null })
  expect(await store.review(row.id)).toEqual({ advanced: false, reason: 'not_due' })
  const reviewPolicy = { kind: 'custom', version: 1, cycle: 2, minutes: [2, 90] }
  await store.update(row.id, { nextReviewAt: Date.now() - 10000, reviewPolicy })
  const saved = await db.mistakes.get(row.id)
  for (const patch of [{ cycle: 1 }, { version: 2 }, { minutes: [2, 60] }]) {
    const old = { ...saved, reviewPolicy: { ...reviewPolicy, ...patch } }
    expect(await store.review(row.id, true, old)).toEqual({ advanced: false, reason: 'changed' })
  }
  expect((await db.mistakes.get(row.id)).history).toEqual([])
  expect((await store.review(row.id, true, saved)).advanced).toBe(true)
  expect((await db.mistakes.get(row.id)).history[0].cycle).toBe(2)
})
