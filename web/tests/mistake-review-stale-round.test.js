import { expect, it } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useMistakesStore } from '../src/stores/mistakes'
import { enqueueRecord } from '../src/sync/engine'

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
