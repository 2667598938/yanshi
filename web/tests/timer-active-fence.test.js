import { createPinia, setActivePinia } from 'pinia'
import { it, afterEach, expect, vi } from 'vitest'
import { activateAccount, db, currentKey } from '../src/db'
import { useTimerStore } from '../src/stores/timer'
import { timerApi } from '../src/api'
vi.mock('../src/api', () => ({
  timerApi: { start: vi.fn(), release: vi.fn().mockResolvedValue({}) },
}))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true, user: { id: 734 } }),
}))
const stores = []
function tab() {
  setActivePinia(createPinia())
  const store = useTimerStore()
  stores.push(store)
  return store
}
const round = { subjectId: 'math', mode: 'stopwatch' }
async function openTwo() {
  await activateAccount(734)
  timerApi.start
    .mockResolvedValueOnce({ generation: 'first' })
    .mockResolvedValueOnce({ generation: 'second' })
  const a = tab()
  expect(await a.start(round)).toBe(true)
  const b = tab()
  await b.resumeOnLoad()
  expect(b.current.id).toBe(a.current.id)
  return [a, b]
}
afterEach(async () => {
  for (const store of stores.splice(0)) {
    store.current = null
    store.rest = null
    store.stopTicker()
  }
  vi.restoreAllMocks()
  timerApi.start.mockReset()
  timerApi.release.mockClear()
  for (const account of [734, 735]) {
    await activateAccount(account)
    localStorage.removeItem(currentKey())
    localStorage.removeItem(currentKey() + ':cycle')
    await db.delete()
  }
  await activateAccount(null)
})
it.each(['pause', '409', 'finish', 'resume'])(
  '旧标签 %s 不覆写、释放或重复保存后一轮',
  async (action) => {
    const [main, old] = await openTwo()
    if (action === 'resume') {
      await main.pause()
      await old.resumeOnLoad()
    }
    const first = main.current.id
    await main.abort()
    expect(await main.start(round)).toBe(true)
    const second = main.current.id
    const snapshot = localStorage.getItem(currentKey())
    expect(first).not.toEqual(second)
    if (action === '409') {
      old.current.leaseLost = true
      old.current.paused = true
      await old.saveCurrent()
    } else if (action === 'finish') await old.finish(false)
    else await old[action]()
    expect(localStorage.getItem(currentKey())).toBe(snapshot)
    expect(old.current).toMatchObject({ id: second, paused: false, leaseGeneration: 'second' })
    expect(old.leaseLost).toBe(false)
    expect(timerApi.release).toHaveBeenCalledTimes(1)
    const reload = tab()
    await reload.resumeOnLoad()
    expect(reload.current.id).toBe(second)
    await reload.pause()
    expect(reload.current.paused).toBe(true)
    await reload.resume()
    expect(reload.current.paused).toBe(false)
    await reload.finish(false)
    expect(await main.finish(false)).toBeUndefined()
    expect(main.current).toBeNull()
    expect(timerApi.release).toHaveBeenCalledTimes(2)
    const rows = await db.sessions.toArray()
    expect(rows.map((s) => s.id).sort()).toEqual([first, second].sort())
    expect(rows.every((s) => !('localRevision' in s))).toBe(true)
    expect((await db.outbox.toArray()).map((r) => r.recordId).sort()).toEqual(
      [first, second].sort(),
    )
    expect(localStorage.getItem(currentKey())).toBeNull()
  },
)
it('同会话的旧版本不能跳过新暂停状态直接结束，必须重新确认', async () => {
  const [main, old] = await openTwo()
  await main.pause()
  expect(await old.finish(false)).toBeUndefined()
  expect(old.current).toMatchObject({ id: main.current.id, paused: true })
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
  expect(timerApi.release).not.toHaveBeenCalled()
  await old.abort()
  expect(await db.sessions.count()).toBe(1)
})
it('启动时只读旧版有效快照，第一笔暂停创建本地版本；丢失镜像后能恢复，已结束不会复活', async () => {
  await activateAccount(734)
  const legacy = {
    id: 'legacy',
    deviceId: 'desktop',
    startedAt: Date.now() - 3000,
    pauseAccum: 0,
    mode: 'stopwatch',
    paused: false,
  }
  localStorage.setItem(currentKey(), JSON.stringify(legacy))
  const old = tab()
  await old.resumeOnLoad()
  await old.pause()
  localStorage.removeItem(currentKey())
  const reload = tab()
  await reload.resumeOnLoad()
  expect(reload.current).toMatchObject({ id: 'legacy', paused: true })
  await reload.abort()
  localStorage.setItem(currentKey(), JSON.stringify(legacy))
  await reload.resumeOnLoad()
  expect(reload.current).toBeNull()
  expect(localStorage.getItem(currentKey())).toBeNull()
  expect(await db.sessions.count()).toBe(1)
})
it('换账号后晚到的旧标签不能把相同 ID 的另一轮写成暂停', async () => {
  const [main, old] = await openTwo()
  const a = main.current.id
  const oldKey = currentKey()
  const first = localStorage.getItem(oldKey)
  await activateAccount(735)
  const other = {
    ...JSON.parse(first),
    leaseClaimId: crypto.randomUUID(),
    leaseGeneration: 'other',
  }
  localStorage.setItem(currentKey(), JSON.stringify(other))
  await old.pause()
  expect(JSON.parse(localStorage.getItem(currentKey()))).toMatchObject({
    id: a,
    paused: false,
    leaseGeneration: 'other',
  })
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
  expect(localStorage.getItem(oldKey)).toBe(first)
})
