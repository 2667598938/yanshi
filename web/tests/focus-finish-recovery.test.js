import Dexie from 'dexie'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, currentKey, db, localAccountScope } from '../src/platform/db'
import { useTimerStore } from '../src/features/study/stores/timer'

const firstAccount = 726
const secondAccount = 727
let timer

function newTimer() {
  const pinia = createPinia()
  setActivePinia(pinia)
  timer = useTimerStore(pinia)
  return timer
}

function stopTimer(store) {
  if (!store) return
  store.current = null
  store.rest = null
  store.stopTicker()
}

async function beginSession() {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(firstAccount)
  const store = newTimer()
  expect(await store.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
  vi.setSystemTime(Date.now() + 125000)
  return store
}

async function holdFinishReceipt(store) {
  const accountDb = localAccountScope().db
  const transaction = accountDb.transaction.bind(accountDb)
  const committed = Promise.withResolvers()
  const release = Promise.withResolvers()
  vi.spyOn(accountDb, 'transaction').mockImplementationOnce(async (...args) => {
    try {
      const result = await transaction(...args)
      committed.resolve()
      await release.promise
      return result
    } catch (error) {
      committed.reject(error)
      throw error
    }
  })
  const finishing = store.finish(false, '原专注')
  await committed.promise
  return { finishing, release: release.resolve }
}

function expectSavedSession(rows, id) {
  expect(rows).toHaveLength(1)
  expect(rows[0]).toMatchObject({ id, status: 'done', actualSec: 125 })
}

afterEach(async () => {
  stopTimer(timer)
  timer = undefined
  vi.restoreAllMocks()
  for (const userId of [firstAccount, secondAccount, null]) {
    await activateAccount(userId)
    localStorage.removeItem(currentKey())
    localStorage.removeItem(`${currentKey()}:cycle`)
    await db.delete()
  }
  await activateAccount(null)
})

it('保存尚未提交而页面中断时，启动恢复原会话后可再次保存', async () => {
  const old = await beginSession()
  const id = old.current.id
  const key = currentKey()
  const snapshot = localStorage.getItem(key)
  const writing = Promise.withResolvers()
  const interrupt = Promise.withResolvers()
  vi.spyOn(db.sessions, 'add').mockImplementationOnce(() => {
    writing.resolve()
    return Dexie.waitFor(interrupt.promise)
  })

  const finish = old.finish(false)
  const failure = expect(finish).rejects.toThrow('interrupted before commit')
  await writing.promise
  try {
    expect(localStorage.getItem(key)).toBe(snapshot)
    // The discarded page must not repair the snapshot from its error callback.
    old.claimGeneration += 1
  } finally {
    interrupt.reject(new Error('interrupted before commit'))
    await failure
  }
  expect(await db.sessions.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
  expect(localStorage.getItem(key)).toBe(snapshot)

  db.close()
  await activateAccount(firstAccount)
  const recovered = newTimer()
  await recovered.load()
  await recovered.resumeOnLoad()
  expect(recovered.current).toMatchObject({ id, mode: 'stopwatch' })
  expect(await recovered.finish(false)).toMatchObject({ id, actualSec: 125 })
  expectSavedSession(await db.sessions.toArray(), id)
  expect(await db.outbox.toArray()).toMatchObject([{ recordId: id, type: 'session' }])
})

it.each([
  { scenario: '同账号开始新专注', account: firstAccount },
  { scenario: '切换账号后开始专注', account: secondAccount },
])('提交后重开不重复结算，$scenario不受旧回执影响', async ({ account }) => {
  const old = await beginSession()
  const id = old.current.id
  const oldKey = currentKey()
  const receipt = await holdFinishReceipt(old)
  try {
    expect(JSON.parse(localStorage.getItem(oldKey))).toMatchObject({ id })
    expectSavedSession(await db.sessions.toArray(), id)
    expect(await db.outbox.toArray()).toMatchObject([{ recordId: id, type: 'session' }])

    db.close()
    await activateAccount(firstAccount)
    let recovered = newTimer()
    await recovered.load()
    await recovered.resumeOnLoad()
    expect(recovered.current).toBeNull()
    expectSavedSession(recovered.effectiveSessions, id)
    expect(recovered.totalMin * 60).toBeCloseTo(125)
    expect(localStorage.getItem(oldKey)).toBeNull()

    if (account !== firstAccount) {
      await activateAccount(account)
      recovered = newTimer()
      await recovered.load()
      await recovered.resumeOnLoad()
      expect(recovered.effectiveSessions).toEqual([])
      expect(await db.outbox.count()).toBe(0)
    }
    expect(await recovered.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    const newKey = currentKey()
    const newSnapshot = localStorage.getItem(newKey)
    expect(recovered.current.id).not.toBe(id)
    receipt.release()
    await expect(receipt.finishing).resolves.toMatchObject({ id, actualSec: 125 })
    expect(localStorage.getItem(newKey)).toBe(newSnapshot)
    expect(recovered.rest).toBeNull()
    expect(localStorage.getItem(`${newKey}:cycle`)).toBeNull()

    if (account !== firstAccount) await activateAccount(firstAccount)
    expectSavedSession(await db.sessions.toArray(), id)
    expect(await db.outbox.toArray()).toMatchObject([{ recordId: id, type: 'session' }])
  } finally {
    receipt.release()
    await receipt.finishing
    stopTimer(old)
  }
})

it('已保存的同 ID 会话作为原结果返回，重试不改时长或待发', async () => {
  const store = await beginSession()
  const { id, startedAt, subjectId } = store.current
  const saved = {
    id,
    subjectId,
    mode: 'stopwatch',
    status: 'done',
    startedAt,
    endedAt: startedAt + 60000,
    actualSec: 60,
  }
  await db.sessions.add(saved)
  await db.outbox.add({ recordId: id, type: 'session', record: saved })

  expect(await store.finish(false)).toEqual(saved)
  expect(store.lastFinished.session).toEqual(saved)
  expect(store.effectiveSessions).toEqual([saved])
  expect(await db.sessions.toArray()).toEqual([saved])
  expect(await db.outbox.toArray()).toMatchObject([{ recordId: id, record: saved }])
  expect(localStorage.getItem(currentKey())).toBeNull()
})

it.each([true, false])('游客专注刷新后只在本机结算，原来源可信标记为 %s', async (knownSource) => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-12-06T12:00:00+08:00'))
  await activateAccount(null)
  const original = newTimer()
  expect(await original.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
  if (!knownSource) {
    delete original.current.source
    original.saveCurrent()
  }
  const id = original.current.id
  vi.setSystemTime(Date.now() + 125000)
  stopTimer(original)

  db.close()
  await activateAccount(null)
  const recovered = newTimer()
  await recovered.load()
  await recovered.resumeOnLoad()
  expect(recovered.current.id).toBe(id)
  const record = await recovered.finish(false)
  expect(record).toMatchObject({ id, actualSec: 125 })
  expect(record.source).toBe(knownSource ? 'guest_local' : undefined)
  expect(await db.sessions.toArray()).toEqual([record])
  expect(await db.outbox.count()).toBe(0)
  expect(localStorage.getItem(currentKey())).toBeNull()

  await activateAccount(firstAccount)
  expect(await db.sessions.get(id)).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})
