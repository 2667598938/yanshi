import Dexie from 'dexie'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, db, localAccountScope } from '../src/db'
import { enqueueRecord, writeRecord, patchRecord, enqueueDelete, resetSyncRuntime } from '../src/sync/engine'
import { restoreBackup } from '../src/utils/restore'

vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: true }) }))
vi.mock('../src/api', () => ({ syncApi: {}, attachmentApi: {} }))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))

afterEach(async () => {
  resetSyncRuntime()
  vi.clearAllTimers()
  for (const id of [9181, 9182]) { await activateAccount(id); await db.delete() }
  await activateAccount(null)
})

it('旧账号队列查询迟到时拒绝入队，不把旧记录写入新账号', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await activateAccount(9181)
  const source = localAccountScope().db
  let release
  vi.spyOn(source.outbox, 'where').mockReturnValueOnce({ equals: () => ({ first: () => new Promise(resolve => { release = resolve }) }) })
  const pending = enqueueRecord('tasks', { id: 'private-a-task', title: '账号 A 私有内容' })
  await activateAccount(9182)
  release(undefined)
  await expect(pending).rejects.toThrow('账号已切换')
  expect(await db.outbox.count()).toBe(0)
  await activateAccount(9181)
  expect(await db.outbox.count()).toBe(0)
})

it('写入显式旧账号作用域在 A→B→A 后仍失效，不写任务或队列', async () => {
  await activateAccount(9181)
  const scope = localAccountScope()
  await activateAccount(9182)
  await activateAccount(9181)
  await expect(writeRecord('tasks', { id: 'stale-task' }, { scope })).rejects.toThrow('账号已切换')
  expect(await db.tasks.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it('预览旧版无 ownerId 备份后换号，恢复必须重新确认账号，不能写入新库', async () => {
  await activateAccount(9181)
  const scope = localAccountScope()
  const backup = { app: 'yanshi', version: 4, subjects: [], sessions: [], mistakes: [], tasks: [{ id: 'legacy-private', title: '旧备份任务' }] }
  await activateAccount(9182)
  await expect(restoreBackup(backup, { scope })).rejects.toThrow('账号已切换')
  expect(await db.tasks.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it.each(['write', 'patch', 'delete'])('事务中途换号时 %s 回滚原账号修改且不污染新账号队列', async action => {
  const id = 'same-id-in-two-accounts'
  await activateAccount(9182)
  await db.tasks.put({ id, title: '账号 B 保留', _rev: 7 })
  await activateAccount(9181)
  const baseline = { id, title: '账号 A 原稿', _rev: 2 }
  await db.tasks.put(baseline)
  const source = localAccountScope().db
  let release, entered
  const waiting = new Promise(resolve => { entered = resolve })
  vi.spyOn(source.outbox, 'where').mockReturnValueOnce({ equals: () => ({ first: () => {
    entered()
    return Dexie.waitFor(new Promise(resolve => { release = resolve }))
  } }) })
  const operation = action === 'write' ? writeRecord('tasks', { ...baseline, title: '账号 A 新稿' })
    : action === 'patch' ? patchRecord('tasks', id, { title: '账号 A 新稿' }) : enqueueDelete('tasks', id)
  const outcome = operation.then(() => null, error => error)
  await waiting
  await activateAccount(9182)
  release(undefined)
  expect(await outcome).toBeInstanceOf(Error)
  expect(await db.tasks.get(id)).toEqual({ id, title: '账号 B 保留', _rev: 7 })
  expect(await db.outbox.count()).toBe(0)
  await activateAccount(9181)
  expect(await db.tasks.get(id)).toEqual(baseline)
  expect(await db.outbox.count()).toBe(0)
})
