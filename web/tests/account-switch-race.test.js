import Dexie from 'dexie'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { syncApi } from '../src/api'
import { resetSyncRuntime } from '../src/sync/engine'

vi.mock('../src/api', () => ({
  authApi: { login: vi.fn(), logout: vi.fn() },
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  vi.stubGlobal('document', { addEventListener: vi.fn() })
  syncApi.records.mockResolvedValue({ records: [] })
  await activateAccount(31)
  const auth = useAuthStore()
  auth.user = { id: 31, nickname: '甲' }
  auth.accessToken = 'token-a'
  auth.persist()
})
afterEach(async () => {
  resetSyncRuntime()
  vi.clearAllTimers()
  vi.useRealTimers()
  await activateAccount(null)
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})

it('并发 activateAccount 串行落定，切换窗口内全局 db 代理 fail-closed', async () => {
  await db.tasks.put({ id: 'a-only', title: '甲的任务' })
  await activateAccount(32)
  await db.tasks.put({ id: 'b-only', title: '乙的任务' })
  await activateAccount(31)

  const switches = [activateAccount(32), activateAccount(31), activateAccount(32)]
  expect(() => db.tasks).toThrow('账号切换中')
  await Promise.all(switches)
  expect(activeAccountId()).toBe(32)
  expect((await db.tasks.toArray()).map((row) => row.id)).toEqual(['b-only'])
  await activateAccount(31)
  expect((await db.tasks.toArray()).map((row) => row.id)).toEqual(['a-only'])
})

it('并发 acceptSession 串行，最终登录态与本地库同属最后一个账号', async () => {
  await db.tasks.put({ id: 'a-only' })
  const auth = useAuthStore()
  const first = auth.acceptSession({
    access_token: 'token-b',
    user: { id: 32, nickname: '乙' },
  })
  const second = auth.acceptSession({
    access_token: 'token-c',
    user: { id: 33, nickname: '丙' },
  })
  await Promise.all([first, second])
  expect(auth.user.id).toBe(33)
  expect(auth.accessToken).toBe('token-c')
  expect(activeAccountId()).toBe(33)
  expect(await db.tasks.get('a-only')).toBeUndefined()
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(33)
})

it('切库后载入失败时回滚登录态与本地库，不留错位状态', async () => {
  await db.tasks.put({ id: 'a-only', title: '甲的任务' })
  const failSeed = (instance) => {
    if (instance.name === 'yanshi_db_u42')
      instance.on('ready', () => {
        instance.subjects.hook('creating', () => {
          throw new Error('seed failed')
        })
      })
  }
  Dexie.addons.push(failSeed)
  const auth = useAuthStore()
  try {
    await expect(
      auth.acceptSession({ access_token: 'token-x', user: { id: 42, nickname: '丁' } }),
    ).rejects.toThrow('seed failed')
  } finally {
    Dexie.addons.splice(Dexie.addons.indexOf(failSeed), 1)
  }
  expect(auth.user.id).toBe(31)
  expect(auth.accessToken).toBe('token-a')
  expect(activeAccountId()).toBe(31)
  expect(JSON.parse(localStorage.getItem('yanshi:session')).id).toBe(31)
  expect((await db.tasks.get('a-only')).title).toBe('甲的任务')
})
