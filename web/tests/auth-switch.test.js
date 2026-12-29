import Dexie from 'dexie'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount, activeAccountId, LEGACY_SESS_KEY, MIGRATE_FLAG } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { authApi, syncApi } from '../src/api'
import {
  enqueueRecord,
  syncNow,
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
  authApi: { login: vi.fn(), logout: vi.fn() },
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
