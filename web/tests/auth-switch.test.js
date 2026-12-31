import Dexie from 'dexie'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount, activeAccountId, LEGACY_SESS_KEY, MIGRATE_FLAG } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useTasksStore } from '../src/stores/tasks'
import { afterLogin } from '../src/sync/account'
import { authApi, syncApi } from '../src/api'
import {
  enqueueRecord,
  syncNow,
  resolveConflict,
  syncState,
  resetSyncRuntime,
  writeRecord,
  waitForSync,
} from '../src/sync/engine'
import {
  askConfirm,
  askInput,
  confirmCancel,
  confirmOk,
  confirmState,
} from '../src/composables/useConfirm'

vi.mock('../src/api', () => ({
  authApi: { login: vi.fn(), logout: vi.fn(), refresh: vi.fn() },
  groupApi: { presence: vi.fn().mockResolvedValue({}) },
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  vi.stubGlobal('document', { addEventListener: vi.fn() })
  await activateAccount(31)
  const auth = useAuthStore()
  auth.user = { id: 31 }
  auth.accessToken = 'account-a'
  syncApi.records.mockResolvedValue({ records: [] })
  authApi.login.mockResolvedValue({ access_token: 'account-b', user: { id: 32 } })
})
afterEach(async () => {
  resetSyncRuntime()
  vi.clearAllTimers()
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})

it.each(['login', 'logout'])('%s 等待旧同步批次结束，再切换凭证和本地库', async (action) => {
  const auth = useAuthStore()
  const row = { id: 'a-pending', title: 'A 的未同步任务' }
  await db.tasks.put(row)
  await enqueueRecord('tasks', row)
  let release
  syncApi.commands.mockImplementation(
    () =>
      new Promise((resolve) => {
        release = resolve
      }),
  )
  const running = syncNow()
  await vi.waitFor(() => expect(release).toBeTypeOf('function'))
  const switching = action === 'login' ? auth.login('b@example.com', 'password') : auth.logout()
  await new Promise((resolve) => setImmediate(resolve))
  expect(authApi[action]).not.toHaveBeenCalled()
  expect(auth.user.id).toBe(31)
  expect(activeAccountId()).toBe(31)
  release({ changed: [] })
  await running
  await switching
  expect(activeAccountId()).toBe(action === 'login' ? 32 : null)
  expect(await db.tasks.get('a-pending')).toBeUndefined()
  await activateAccount(31)
  expect((await db.tasks.get('a-pending')).title).toBe('A 的未同步任务')
  expect(await db.outbox.where('recordId').equals('a-pending').count()).toBe(1)
})

it.each(['login', 'logout', 'replace', 'relogin'])(
  '%s 取消当前和排队的旧会话对话框，清空输入且不影响新会话',
  async (action) => {
    const auth = useAuthStore()
    const abort = new AbortController()
    const active = askInput('旧账号编辑', { initialValue: '旧账号内容', placeholder: '旧提示' })
    const queued = askConfirm('旧账号删除', { signal: abort.signal })
    const another = askInput('待编辑')
    try {
      auth.setUser({ ...auth.user, nickname: '只更新资料' })
      expect(confirmState.inputValue).toBe('旧账号内容')
      if (action === 'replace') auth.setUser({ id: 32 })
      if (action === 'login') await auth.login('new@example.invalid', 'fixture')
      if (action === 'logout') await auth.logout()
      if (action === 'relogin') await auth.acceptSession({ access_token: 'new', user: { id: 31 } })
      expect(confirmState).toMatchObject({
        visible: false,
        message: '',
        inputValue: '',
        inputPlaceholder: '',
      })
      await expect(Promise.all([active, queued, another])).resolves.toEqual([null, false, null])
      const next = askConfirm('当前账号确认')
      abort.abort()
      expect(confirmState.message).toBe('当前账号确认')
      confirmOk()
      await expect(next).resolves.toBe(true)
    } finally {
      while (confirmState.visible) confirmCancel()
    }
  },
)

it('游客登录后，未确认导入的任务仍只在游客库中', async () => {
  const auth = useAuthStore()
  await activateAccount(null)
  auth.user = null
  auth.accessToken = ''
  const guestTask = { id: 'guest-task', title: '游客设备上的任务' }
  await db.tasks.put(guestTask)

  await auth.login('b@example.invalid', 'fixture-password')
  expect(activeAccountId()).toBe(32)
  expect(await db.tasks.get(guestTask.id)).toBeUndefined()
  expect(await db.outbox.where('recordId').equals(guestTask.id).count()).toBe(0)

  await activateAccount(null)
  expect(await db.tasks.get(guestTask.id)).toEqual(guestTask)
})

it('账号启动时不迁移无账号归属的旧本地计时，退出后仍可在游客库中读取', async () => {
  const auth = useAuthStore()
  const legacySession = { id: 'legacy-timer', status: 'done', actualSec: 900, date: '2020-01-01' }
  localStorage.removeItem(MIGRATE_FLAG)
  localStorage.setItem(LEGACY_SESS_KEY, JSON.stringify([legacySession]))
  try {
    await auth.login('b@example.invalid', 'fixture-password')
    expect(await db.sessions.get(legacySession.id)).toBeUndefined()
    expect(localStorage.getItem(MIGRATE_FLAG)).toBeNull()

    await auth.logout()
    expect(await db.sessions.get(legacySession.id)).toMatchObject({ actualSec: 900 })
  } finally {
    localStorage.removeItem(LEGACY_SESS_KEY)
    localStorage.removeItem(MIGRATE_FLAG)
  }
})

it.each([31, 32])('旧登出回执迟到时保留新会话和本地库，当前账号为 %i', async (id) => {
  const auth = useAuthStore()
  let finish
  authApi.logout.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const closing = auth.logout()
  await vi.waitFor(() => expect(finish).toBeTypeOf('function'))
  authApi.login.mockResolvedValueOnce({ access_token: 'new-login', user: { id } })
  await auth.login('new@example.invalid', 'fixture-password')
  finish()
  await closing
  expect(auth.user?.id).toBe(id)
  expect(auth.accessToken).toBe('new-login')
  expect(activeAccountId()).toBe(id)
})

it('等待同步期间身份变更不再发出旧登出请求', async () => {
  const auth = useAuthStore()
  authApi.logout.mockClear()
  const closing = auth.logout()
  auth.sessionGeneration++
  auth.user = { id: 32 }
  auth.accessToken = 'other'
  await closing
  expect(authApi.logout).not.toHaveBeenCalled()
  expect(auth.user?.id).toBe(32)
})

it('激活时缓存空间不足，不得把旧库任务交给新账号，重新登录后可同步', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'old-only', title: '旧账号离线任务' })
  const setItem = localStorage.setItem.bind(localStorage)
  const fault = vi.spyOn(localStorage, 'setItem').mockImplementation((key, value) => {
    if (key === 'yanshi:session') throw new DOMException('quota', 'QuotaExceededError')
    setItem(key, value)
  })
  syncApi.commands.mockResolvedValue({ changed: [] })
  await expect(auth.acceptSession({ access_token: 'account-b', user: { id: 32 } })).rejects.toThrow(
    'quota',
  )
  await vi.advanceTimersByTimeAsync(1)
  await waitForSync()
  await syncNow()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(auth.accessToken).toBe('')
  expect(auth.isLoggedIn).toBe(false)
  fault.mockRestore()

  await auth.acceptSession({ access_token: 'account-b', user: { id: 32 } })
  await syncNow()
  expect(activeAccountId()).toBe(32)
  expect(await db.tasks.get('old-only')).toBeUndefined()
  expect(
    syncApi.commands.mock.calls.flatMap(([, changes]) => changes).some((c) => c.id === 'old-only'),
  ).toBe(false)
  await activateAccount(31)
  expect(await db.outbox.where('recordId').equals('old-only').count()).toBe(1)
})

it.each([
  [31, true],
  [32, false],
  [null, false],
])('账号 %s 激活中或库归属不符时阻止同步', async (id, activating) => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'pending-owner', title: 'A' })
  auth.user = { id }
  auth.activatingAccount = activating
  syncApi.commands.mockResolvedValue({ changed: [] })
  await syncNow()
  await vi.advanceTimersByTimeAsync(2000)
  await waitForSync()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.count()).toBe(1)
})

it('先前登录的响应迟到时，不替换已就绪的后续账号', async () => {
  const auth = useAuthStore()
  const first = Promise.withResolvers()
  const started = Promise.withResolvers()
  authApi.login.mockImplementationOnce(() => {
    started.resolve()
    return first.promise
  })
  const late = auth.login('old@example.invalid', 'fixture').catch((error) => error)
  await started.promise
  await auth.acceptSession({ access_token: 'current', user: { id: 33 } })
  await writeRecord('tasks', { id: 'current-task', title: '当前离线任务' })
  first.resolve({ access_token: 'previous', user: { id: 32 } })
  const result = await late
  expect(auth.user?.id).toBe(33)
  expect(auth.accessToken).toBe('current')
  expect(activeAccountId()).toBe(33)
  expect(await db.outbox.where('recordId').equals('current-task').count()).toBe(1)
  expect(result).toBeInstanceOf(Error)
})

it.each([31, 33])('交叠激活后停在账号 %i，迟到的旧库不能改变当前资料和同步归属', async (target) => {
  const auth = useAuthStore()
  await activateAccount(32)
  await db.kv.put({
    key: 'profile',
    id: 'profile',
    syncType: 'profile',
    value: { nickname: '旧资料' },
  })
  await writeRecord('tasks', { id: 'previous-task', title: '旧离线任务' })
  await activateAccount(31)
  const oldOpen = Dexie.prototype.open
  const first = Promise.withResolvers()
  const started = Promise.withResolvers()
  const gate = vi.spyOn(Dexie.prototype, 'open').mockImplementation(function (...args) {
    if (this.name !== 'yanshi_db_u32') return oldOpen.apply(this, args)
    started.resolve()
    return first.promise.then(() => oldOpen.apply(this, args))
  })
  const late = auth
    .acceptSession({ access_token: 'previous', user: { id: 32 } })
    .catch((error) => error)
  await started.promise
  try {
    await auth.acceptSession({
      access_token: 'current',
      user: { id: target, nickname: '当前资料' },
    })
  } finally {
    first.resolve()
    gate.mockRestore()
  }
  expect(await late).toBeInstanceOf(Error)
  expect.soft(activeAccountId()).toBe(target)
  expect.soft(auth.user).toMatchObject({ id: target, nickname: '当前资料' })
  expect
    .soft(JSON.parse(localStorage.getItem('yanshi:session')))
    .toMatchObject({ id: target, nickname: '当前资料' })
  expect.soft(await db.tasks.get('previous-task')).toBeUndefined()
  expect(auth.activatingAccount).toBe(false)
  await writeRecord('tasks', { id: 'current-task', title: '当前离线任务' })
  syncApi.commands.mockResolvedValue({ changed: [] })
  await syncNow()
  const sent = syncApi.commands.mock.calls.flatMap(([, rows]) => rows.map((row) => row.id))
  expect.soft(sent).toContain('current-task')
  expect.soft(sent).not.toContain('previous-task')
  await activateAccount(32)
  expect(await db.outbox.where('recordId').equals('previous-task').count()).toBe(1)
  expect(await db.tasks.get('current-task')).toBeUndefined()
})

it('读取旧账号的列表时发生换号，旧查询结果不得写入新页面', async () => {
  const auth = useAuthStore()
  await activateAccount(32)
  await db.tasks.put({ id: 'old-32', title: '旧任务' })
  await activateAccount(31)
  await db.tasks.put({ id: 'current-31', title: '当前任务' })
  const gate = Promise.withResolvers()
  const started = Promise.withResolvers()
  const open = Dexie.prototype.open
  const spy = vi.spyOn(Dexie.prototype, 'open').mockImplementation(async function (...args) {
    const result = await open.apply(this, args)
    if (this.name === 'yanshi_db_u32') {
      const original = this.tasks.toArray.bind(this.tasks)
      this.tasks.toArray = async () => {
        const rows = await original()
        started.resolve()
        await gate.promise
        return rows
      }
    }
    return result
  })
  const old = auth.acceptSession({ access_token: 'old', user: { id: 32 } }).catch((e) => e)
  await started.promise
  try {
    await auth.acceptSession({ access_token: 'new', user: { id: 31 } })
  } finally {
    spy.mockRestore()
    gate.resolve()
  }
  expect(await old).toBeInstanceOf(Error)
  expect(activeAccountId()).toBe(31)
  expect(useTasksStore().list.map((x) => x.id)).toEqual(['current-31'])
})

it('旧登录完成前退出，迟到凭证不得重开已退出账号', async () => {
  const auth = useAuthStore()
  const late = Promise.withResolvers()
  const started = Promise.withResolvers()
  authApi.login.mockImplementationOnce(() => {
    started.resolve()
    return late.promise
  })
  const pending = auth.login('early@example.invalid', 'fixture').catch((e) => e)
  await started.promise
  await auth.logout()
  late.resolve({ access_token: 'late', user: { id: 32 } })
  expect(await pending).toBeInstanceOf(Error)
  expect(auth.isLoggedIn).toBe(false)
  expect(activeAccountId()).toBeNull()
  expect(localStorage.getItem('yanshi:session')).toBeNull()
})

it('目标库打开失败后切到游客，重试只发送本人的待同步改动', async () => {
  const auth = useAuthStore()
  await writeRecord('tasks', { id: 'only-31', title: '当前账号' })
  const open = Dexie.prototype.open
  const spy = vi.spyOn(Dexie.prototype, 'open').mockImplementation(function (...args) {
    if (this.name === 'yanshi_db_u32') return Promise.reject(new Error('open interrupted'))
    return open.apply(this, args)
  })
  try {
    await expect(auth.acceptSession({ access_token: 'pending', user: { id: 32 } })).rejects.toThrow(
      'open interrupted',
    )
  } finally {
    spy.mockRestore()
  }
  expect(activeAccountId()).toBeNull()
  expect(auth.user).toBeNull()
  expect(await db.outbox.count()).toBe(0)
  expect(useTasksStore().list).toEqual([])
  await auth.acceptSession({ access_token: 'retry', user: { id: 32 } })
  await writeRecord('tasks', { id: 'only-32', title: '重试成功' })
  syncApi.commands.mockResolvedValue({ changed: [] })
  await syncNow()
  const sent = syncApi.commands.mock.calls.flatMap(([, changes]) => changes.map((x) => x.id))
  expect(sent).toContain('only-32')
  expect(sent).not.toContain('only-31')
  await activateAccount(31)
  expect(await db.outbox.where('recordId').equals('only-31').count()).toBe(1)
})

it.each([31, 32])('启动恢复账号 %i 时缓存写入中断，停止同步并保留原账号待发项', async (id) => {
  const auth = useAuthStore()
  auth.persist()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'saved-31', title: '待同步' })
  const pending = await db.outbox.toArray()
  authApi.refresh.mockResolvedValueOnce({ access_token: 'restored', user: { id } })
  const failure = vi.spyOn(auth, 'persist').mockImplementationOnce(() => {
    throw new DOMException('cache unavailable', 'QuotaExceededError')
  })
  try {
    await expect(auth.restore({ reportUnavailable: true })).rejects.toThrow('cache unavailable')
  } finally {
    failure.mockRestore()
  }
  expect(auth.user).toBeNull()
  expect(auth.accessToken).toBe('')
  expect(localStorage.getItem('yanshi:session')).toBeNull()
  await syncNow()
  await vi.advanceTimersByTimeAsync(10)
  await waitForSync()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toEqual(pending)
})

it('启动重试在本人数据全部载入前不发送，读取中断可再次重试', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'only-31', title: '缓存中的任务' })
  const pending = await db.outbox.toArray()
  authApi.refresh.mockResolvedValue({ access_token: 'restored', user: { id: 31 } })
  syncApi.commands.mockResolvedValue({ changed: [] })
  expect(await auth.restore()).toBe(true)
  await vi.advanceTimersByTimeAsync(10)
  await waitForSync()
  expect.soft(syncApi.commands).not.toHaveBeenCalled()
  expect.soft(syncApi.records).not.toHaveBeenCalled()
  const failure = vi.spyOn(db.tasks, 'toArray').mockRejectedValueOnce(new Error('read interrupted'))
  try {
    await expect(afterLogin(31)).rejects.toThrow('read interrupted')
  } finally {
    failure.mockRestore()
  }
  await syncNow()
  expect.soft(syncApi.commands).not.toHaveBeenCalled()
  expect.soft(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toEqual(pending)

  expect(await auth.restore()).toBe(true)
  const gate = Promise.withResolvers()
  const reading = Promise.withResolvers()
  const read = db.tasks.toArray.bind(db.tasks)
  const spy = vi.spyOn(db.tasks, 'toArray').mockImplementationOnce(async () => {
    reading.resolve()
    await gate.promise
    return read()
  })
  const activation = afterLogin(31)
  await reading.promise
  try {
    await syncNow()
    await vi.advanceTimersByTimeAsync(10)
    await waitForSync()
    expect.soft(syncApi.commands).not.toHaveBeenCalled()
    expect.soft(syncApi.records).not.toHaveBeenCalled()
  } finally {
    gate.resolve()
    spy.mockRestore()
    await activation
  }
  expect(syncApi.commands.mock.calls.map(([, items]) => items.map((x) => x.id))).toEqual([
    ['only-31'],
  ])
})

it('断网恢复保留本人缓存，重试完成前不会尝试发送本机改动', async () => {
  const auth = useAuthStore()
  auth.persist()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'offline-31', title: '离线修改' })
  authApi.refresh.mockRejectedValueOnce(new TypeError('offline'))
  expect(await auth.restore({ reportUnavailable: true })).toBe(false)
  expect(auth.user.id).toBe(31)
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(31)
  await syncNow()
  await vi.advanceTimersByTimeAsync(2000)
  await waitForSync()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.where('recordId').equals('offline-31').count()).toBe(1)

  authApi.refresh.mockResolvedValueOnce({ access_token: 'online', user: { id: 31 } })
  syncApi.commands.mockResolvedValue({ changed: [] })
  expect(await auth.restore()).toBe(true)
  await afterLogin(31)
  expect(syncApi.commands.mock.calls.map(([, rows]) => rows.map((r) => r.id))).toEqual([
    ['offline-31'],
  ])
})

it('同一账号上一轮恢复的迟到读取不能提前开放新会话的同步', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'retry-31', title: '再次恢复' })
  authApi.refresh.mockResolvedValueOnce({ access_token: 'old', user: { id: 31 } })
  authApi.refresh.mockResolvedValueOnce({ access_token: 'new', user: { id: 31 } })
  syncApi.commands.mockResolvedValue({ changed: [] })
  expect(await auth.restore()).toBe(true)
  const reading = Promise.withResolvers()
  const release = Promise.withResolvers()
  const spy = vi.spyOn(db.tasks, 'toArray').mockImplementationOnce(async () => {
    reading.resolve()
    return release.promise
  })
  const late = afterLogin(31).catch((error) => error)
  await reading.promise
  try {
    expect(await auth.restore()).toBe(true)
  } finally {
    release.resolve([])
    spy.mockRestore()
  }
  expect(await late).toBeInstanceOf(Error)
  expect(auth.accessToken).toBe('new')
  await syncNow()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  await afterLogin(31)
  expect(syncApi.commands.mock.calls.map(([, rows]) => rows.map((r) => r.id))).toEqual([
    ['retry-31'],
  ])
})

it.each([31, 32])('处理冲突后重新登录账号 %i，迟到的学习列表不覆盖新会话', async (userId) => {
  const auth = useAuthStore()
  const id = 'offline-task'
  const entry = {
    id,
    type: 'task',
    expectedRevision: 0,
    localRecord: { id, type: 'task', title: '本机' },
    serverRevision: 2,
    serverRecord: { id, type: 'task', title: '已确认的版本' },
  }
  await db.tasks.put({ id, title: '本机' })
  await db.syncMeta.put({ key: 'conflict:' + id, value: entry })
  syncState.pendingConflicts.push(entry)
  const reading = Promise.withResolvers()
  const gate = Promise.withResolvers()
  const toArray = db.tasks.toArray.bind(db.tasks)
  const spy = vi.spyOn(db.tasks, 'toArray').mockImplementationOnce(async () => {
    const rows = await toArray()
    reading.resolve()
    await gate.promise
    return rows
  })
  const old = resolveConflict(id, 'cloud')
  await reading.promise
  try {
    expect((await db.tasks.get(id)).title).toBe('已确认的版本')
    await auth.acceptSession({ access_token: 'fresh', user: { id: userId } })
    if (userId === 32) expect(useTasksStore().list).toEqual([])
    await writeRecord('tasks', { id: 'fresh', title: '本轮任务' })
    useTasksStore().list = await db.tasks.toArray()
  } finally {
    gate.resolve()
    spy.mockRestore()
  }
  await old
  expect(activeAccountId()).toBe(userId)
  expect(useTasksStore().list).toEqual(await db.tasks.toArray())
  expect((await db.outbox.toArray()).map((row) => row.recordId)).toEqual(['fresh'])
})

it('本人本机库未就绪时，暂不处理已有冲突，保留两份内容及队列', async () => {
  const auth = useAuthStore()
  const id = 'pending-conflict'
  const entry = {
    id,
    type: 'task',
    expectedRevision: 0,
    localRecord: { id, type: 'task', title: '本机' },
    serverRevision: 1,
    serverRecord: { id, type: 'task', title: '云端' },
  }
  await db.tasks.put({ id, title: '本机' })
  await db.syncMeta.put({ key: 'conflict:' + id, value: entry })
  syncState.pendingConflicts.push(entry)
  auth.awaitingLocalAccount = true
  await expect(resolveConflict(id, 'cloud')).rejects.toThrow()
  expect((await db.tasks.get(id)).title).toBe('本机')
  expect((await db.syncMeta.get('conflict:' + id)).value).toEqual(entry)
  expect(await db.outbox.count()).toBe(0)
  auth.awaitingLocalAccount = false
  await resolveConflict(id, 'cloud')
  expect((await db.tasks.get(id)).title).toBe('云端')
  expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
})

it('缓存身份离线激活后只先续期，Cookie 不属于本人时手动和自动同步均不发数据', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'offline', title: '本人缓存' })
  const pending = await db.outbox.toArray()
  authApi.refresh
    .mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValue({ access_token: 'other', user: { id: 32 } })
  await auth.restore()
  await afterLogin(31)
  await syncNow()
  await vi.advanceTimersByTimeAsync(2000)
  await waitForSync()
  expect(authApi.refresh).toHaveBeenCalledTimes(2)
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toEqual(pending)
})

it('恢复请求等待期间暂停旧会话同步，失败后保留原队列', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'before', title: '恢复前' })
  const pending = await db.outbox.toArray()
  const gate = Promise.withResolvers()
  authApi.refresh.mockReturnValueOnce(gate.promise)
  const restoring = auth.restore()
  await syncNow()
  await vi.advanceTimersByTimeAsync(2000)
  await waitForSync()
  gate.reject(new TypeError('offline'))
  await restoring
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toEqual(pending)
})

it.each(['logout', 'relogin', 'interrupted'])(
  '在途回执遇到 %s，不确认原批次或继续拉取',
  async (action) => {
    const auth = useAuthStore()
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    await writeRecord('tasks', { id: 'held', title: '待回执' })
    const pending = await db.outbox.toArray()
    const gate = Promise.withResolvers()
    const started = Promise.withResolvers()
    syncApi.commands.mockImplementationOnce(async (operationId, changes) => {
      started.resolve()
      await gate.promise
      return {
        operationId,
        changed: changes.map(({ id, record }) => ({ id, record, revision: 1 })),
      }
    })
    const running = syncNow()
    await started.promise
    const batch = await db.syncMeta.get('pendingLearningCommand')
    if (action === 'logout') auth.clear()
    if (action === 'relogin') auth.sessionGeneration++
    if (action === 'interrupted') auth.awaitingLocalAccount = true
    gate.resolve()
    await running
    expect(await db.outbox.toArray()).toEqual(pending)
    expect(await db.syncMeta.get('pendingLearningCommand')).toEqual(batch)
    expect(syncApi.records).not.toHaveBeenCalled()
  },
)

it('加载本人缓存后的凭证更新成功只能恢复原账号待发记录', async () => {
  const auth = useAuthStore()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'offline-retry', title: '本人缓存' })
  authApi.refresh
    .mockRejectedValueOnce(new TypeError('offline'))
    .mockResolvedValueOnce({ access_token: 'renewed-a', user: { id: 31 } })
  syncApi.commands.mockImplementationOnce(async (operationId, changes) => {
    expect(auth.accessToken).toBe('renewed-a')
    return { operationId, changed: changes.map(({ id, record }) => ({ id, record, revision: 1 })) }
  })
  await auth.restore()
  await afterLogin(31)
  expect(auth.accessToken).toBe('renewed-a')
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect(await db.outbox.count()).toBe(0)
})
