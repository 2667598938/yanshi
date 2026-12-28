import { afterEach, expect, it, vi } from 'vitest'
import { db, initDb, LEGACY_SESS_KEY, MIGRATE_FLAG } from '../src/platform/db'

afterEach(async () => {
  vi.restoreAllMocks()
  await db.delete()
  await db.open()
})

it('旧计时和收据一起回滚，重启可重试，移除旧标记后也不重复导入', async () => {
  localStorage.setItem(LEGACY_SESS_KEY, JSON.stringify([{ status: 'done', actualSec: 900 }]))
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(db.syncMeta, 'put').mockRejectedValueOnce(new Error('模拟事务失败'))
  await initDb()
  expect(localStorage.getItem(MIGRATE_FLAG)).toBeNull()
  expect(await db.sessions.count()).toBe(0)
  await initDb()
  expect(localStorage.getItem(MIGRATE_FLAG)).toBe('1')
  localStorage.removeItem(MIGRATE_FLAG)
  await initDb()
  expect(await db.sessions.toArray()).toMatchObject([{ actualSec: 900 }])
  expect(await db.outbox.count()).toBe(0)
})

it('兼容旧迁移标记，且同一编号不会覆盖更新的本地记录', async () => {
  localStorage.setItem(
    LEGACY_SESS_KEY,
    JSON.stringify([{ id: 'existing', status: 'done', actualSec: 5 }]),
  )
  localStorage.setItem(MIGRATE_FLAG, '1')
  await initDb()
  expect(await db.sessions.count()).toBe(0)
  localStorage.removeItem(MIGRATE_FLAG)
  await db.sessions.put({ id: 'existing', actualSec: 12 })
  await initDb()
  expect((await db.sessions.get('existing')).actualSec).toBe(12)
})
