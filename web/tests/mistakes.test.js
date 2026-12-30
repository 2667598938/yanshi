import Dexie from 'dexie'
import { reactive } from 'vue'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount } from '../src/db'
import { useMistakesStore } from '../src/stores/mistakes'
import { afterLogin } from '../src/sync/account'
import { enqueueRecord } from '../src/sync/engine'

it('未到期的自由练习不推进节点；同一到期轮次并发确认只写一次', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '交换积分次序' })
  for (let i = 0; i < 8; i++) await store.review(row.id, true)
  expect(store.list[0].mastered).toBe(0)
  expect(store.list[0].stage).toBe(0)
  await store.update(row.id, { nextReviewAt: Date.now() - 1 })
  await Promise.all([store.review(row.id, true), store.review(row.id, true)])
  const saved = await db.mistakes.get(row.id)
  expect(saved.stage).toBe(1)
  expect(saved.history).toHaveLength(1)
})

vi.mock('../src/sync/engine', () => ({
  enqueueRecord: vi.fn(),
  enqueueDelete: vi.fn(),
  initSyncForUser: vi.fn(),
  resetSyncRuntime: vi.fn(),
}))
beforeEach(async () => {
  await activateAccount(null)
})
afterEach(async () => {
  const { useTimerStore } = await import('../src/stores/timer')
  useTimerStore().current = null
  useTimerStore().stopTicker()
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})

it('实际登录载入本人账号的错题时迁移旧日期，待复习可见并加入同步队列', async () => {
  await activateAccount(21)
  await db.mistakes.put({
    id: 'old',
    stage: 0,
    nextReviewAt: '2020-01-01',
    mastered: 0,
    history: ['keep'],
  })
  await activateAccount(null)
  await afterLogin(21)
  const store = useMistakesStore()
  expect(store.loaded).toBe(true)
  expect(store.dueReview.map((x) => x.id)).toEqual(['old'])
  expect(store.list[0]).toMatchObject({ stage: 3, history: ['keep'] })
  expect(typeof (await db.mistakes.get('old')).nextReviewAt).toBe('number')
  expect(enqueueRecord).toHaveBeenCalledWith(
    'mistakes',
    expect.objectContaining({ id: 'old', stage: 3 }),
    expect.objectContaining({ id: 'old', stage: 0, nextReviewAt: '2020-01-01' }),
  )
})

it('强制刷新用于账号切换/云端拉取，保留 revision，迁移只发生一次', async () => {
  const store = useMistakesStore()
  await store.load()
  await db.mistakes.put({ id: 'cloud', stage: 2, nextReviewAt: '2020-01-01', _rev: 7, mastered: 0 })
  await store.load(true)
  expect(store.dueReview[0]).toMatchObject({ id: 'cloud', stage: 5, _rev: 7 })
  await store.load(true)
  expect(enqueueRecord).toHaveBeenCalledTimes(1)
})

it('旧已掌握记录不重新排期，新格式记录保持原值', async () => {
  const future = Date.now() + 86400000
  await db.mistakes.bulkPut([
    { id: 'mastered', stage: 5, mastered: 1, nextReviewAt: '2020-01-01' },
    { id: 'new', stage: 4, mastered: 0, nextReviewAt: future },
  ])
  await useMistakesStore().load(true)
  expect(await db.mistakes.get('mastered')).toMatchObject({
    nextReviewAt: null,
    mastered: 1,
    stage: 8,
  })
  expect(await db.mistakes.get('new')).toMatchObject({ stage: 4, nextReviewAt: future })
  expect(useMistakesStore().dueReview).toHaveLength(0)
})

it('实际表单传入的响应式标签和两类图片可保存到 IndexedDB', async () => {
  const payload = reactive({
    content: '图片同步测试',
    tags: ['真题'],
    images: [new Blob(['question'])],
    answerImages: [new Blob(['answer'])],
  })
  const row = await useMistakesStore().add(payload)
  const saved = await db.mistakes.get(row.id)
  expect(saved.tags).toEqual(['真题'])
  expect(await saved.images[0].text()).toBe('question')
  expect(await saved.answerImages[0].text()).toBe('answer')
  expect(enqueueRecord).toHaveBeenCalledWith('mistakes', expect.objectContaining({ id: row.id }))
})

it('编辑时响应式数组也可写入，保留原记录而不重复新增', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '原记录' })
  await store.update(
    row.id,
    reactive({ tags: ['高频'], images: [new Blob(['new'])], content: '已修改' }),
  )
  const saved = await db.mistakes.get(row.id)
  expect(saved).toMatchObject({ content: '已修改', tags: ['高频'] })
  expect(await saved.images[0].text()).toBe('new')
  expect(await db.mistakes.count()).toBe(1)
})

it('每次到期后复习响应式记录，保留不同轮次的历史', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '复习' })
  await store.update(row.id, { nextReviewAt: Date.now() - 1 })
  await store.review(row.id, true)
  await store.update(row.id, { nextReviewAt: Date.now() - 1 })
  await store.review(row.id, false)
  const saved = await db.mistakes.get(row.id)
  expect(saved.history).toHaveLength(2)
  expect(saved.history.map((entry) => entry.remembered)).toEqual([true, false])
})

it('入队失败时新增整体回滚，重试只保存一条', async () => {
  const store = useMistakesStore()
  enqueueRecord.mockRejectedValueOnce(new Error('queue full'))
  await expect(store.add({ content: '重试' })).rejects.toThrow('queue full')
  expect(await db.mistakes.count()).toBe(0)
  expect(store.list).toHaveLength(0)
  await store.add({ content: '重试' })
  expect(await db.mistakes.count()).toBe(1)
})

it('编辑入队失败时原始内容仍在，内存与数据库保持一致', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '原始内容' })
  enqueueRecord.mockRejectedValueOnce(new Error('queue full'))
  await expect(store.update(row.id, { content: '新内容' })).rejects.toThrow('queue full')
  expect((await db.mistakes.get(row.id)).content).toBe('原始内容')
  expect(store.list[0].content).toBe('原始内容')
})

it.each([-3600000, 3600000])(
  'T18 设备时钟偏移 %i 毫秒，建题、到期、历史和八节点使用同一校准时间',
  async (offset) => {
    vi.useFakeTimers({ toFake: ['Date'] })
    const base = Date.parse('2026-12-29T23:58:00+08:00')
    localStorage.setItem('yanshi:clock-offset', String(offset))
    vi.setSystemTime(base - offset)
    const store = useMistakesStore()
    const { useClockStore } = await import('../src/stores/clock')
    const clock = useClockStore()
    const row = await store.add({ content: '校时后复习' })
    const minutes = [5, 30, 720, 1440, 2880, 5760, 10080, 21600]
    let previous = base
    for (const [stage, delay] of minutes.entries()) {
      const due = previous + delay * 60000
      expect(store.list[0].nextReviewAt).toBe(due)
      vi.setSystemTime(due - offset - 1)
      clock.tick()
      expect(store.dueReview).toHaveLength(0)
      expect(store.unreviewedCount()).toBe(0)
      expect((await store.review(row.id, true)).advanced).toBe(false)
      vi.setSystemTime(due - offset)
      clock.tick()
      expect(store.dueReview).toHaveLength(1)
      expect(store.unreviewedCount()).toBe(1)
      expect((await store.review(row.id, true)).advanced).toBe(true)
      const saved = await db.mistakes.get(row.id)
      expect(saved.history.at(-1)).toMatchObject({
        fromStage: stage,
        at: due,
        intervalMinutes: delay,
        remembered: true,
      })
      if (!stage) expect(saved.history[0].date).toBe('2026-12-30')
      previous = due
    }
    await store.load(true)
    expect(store.list[0]).toMatchObject({ stage: 8, mastered: 1, nextReviewAt: null })
    expect(store.unreviewedCount()).toBe(0)
    expect((await store.review(row.id, false)).advanced).toBe(false)
    expect(store.list[0].history).toHaveLength(8)
  },
)

it('T18 同阶段下一轮也到期后，旧窗口不能替新一轮确认', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '第一轮未记住' })
  const due = Date.now() - 600000
  await store.update(row.id, { nextReviewAt: due })
  await db.mistakes.update(row.id, {
    nextReviewAt: due + 300000,
    history: [{ at: due, fromStage: 0, remembered: false }],
  })
  enqueueRecord.mockClear()
  expect((await store.review(row.id, true)).advanced).toBe(false)
  expect((await db.mistakes.get(row.id)).history).toHaveLength(1)
  expect(store.list[0].nextReviewAt).toBe(due + 300000)
  expect(enqueueRecord).not.toHaveBeenCalled()
})

it.each([null, 0, Number.NaN, -1])(
  'T18 没有有效到期时间 %s 时不能推进节点',
  async (nextReviewAt) => {
    const store = useMistakesStore()
    const row = await store.add({ content: '没有排期' })
    await store.update(row.id, { nextReviewAt })
    expect(store.unreviewedCount()).toBe(0)
    expect(store.dueReview).toHaveLength(0)
    expect((await store.review(row.id, true)).advanced).toBe(false)
    expect((await db.mistakes.get(row.id)).history).toHaveLength(0)
  },
)

it('T18 收到云端冲突后不覆盖未裁决的复习历史', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '两端冲突' })
  await store.update(row.id, { nextReviewAt: Date.now() - 100 })
  await db.syncMeta.put({ key: 'conflict:' + row.id, record: { stage: 3 } })
  enqueueRecord.mockClear()
  expect(await store.review(row.id, false)).toMatchObject({ advanced: false, conflict: true })
  expect(enqueueRecord).not.toHaveBeenCalled()
  expect((await db.mistakes.get(row.id)).history).toHaveLength(0)
})

it('旧时间戳记录未写阶段编号时按首轮复习，保留已有历史且不改写旧编号', async () => {
  const old = {
    id: 'implicit',
    nextReviewAt: Date.now() - 1000,
    mastered: 0,
    history: [{ date: '2026-10-24' }],
  }
  await db.mistakes.put(old)
  const store = useMistakesStore()
  await store.load()
  expect(store.unreviewedCount()).toBe(1)
  expect(store.dueReview).toHaveLength(1)
  expect(await db.mistakes.get(old.id)).toEqual(old)
  enqueueRecord.mockClear()
  expect(await store.review(old.id, true, old)).toEqual({ advanced: true })
  expect(await store.review(old.id, true, old)).toEqual({ advanced: false })
  const saved = await db.mistakes.get(old.id)
  expect(saved.stage).toBe(1)
  expect(saved.history).toEqual([
    ...old.history,
    expect.objectContaining({ fromStage: 0, intervalMinutes: 5 }),
  ])
  expect(saved.nextReviewAt - saved.history[1].at).toBe(30 * 60000)
  expect(enqueueRecord).toHaveBeenCalledOnce()
})

it.each([null, -1, 8, 0.5, '0'])('显式非法阶段 %s 不按首轮处理', async (stage) => {
  const store = useMistakesStore()
  await db.mistakes.put({ id: 'malformed', stage, nextReviewAt: Date.now() - 1000, mastered: 0 })
  await store.load()
  expect(store.unreviewedCount()).toBe(0)
  expect(store.dueReview).toHaveLength(0)
  expect((await store.review('malformed', true)).advanced).toBe(false)
})

it('另一窗口选定同一到期时刻的不同错题版本，旧页面不得替新版确认复习', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '原题' })
  await store.update(row.id, { nextReviewAt: Date.now() - 100 })
  const shown = { ...store.list[0] }
  await db.mistakes.update(row.id, { content: '另一窗口保留的题目' })
  enqueueRecord.mockClear()
  expect((await store.review(row.id, true, shown)).advanced).toBe(false)
  expect((await db.mistakes.get(row.id)).history).toEqual([])
  expect(store.list[0].content).toBe('另一窗口保留的题目')
  expect(enqueueRecord).not.toHaveBeenCalled()
})
