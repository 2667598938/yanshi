import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import { activateAccount, db, initDb, LEGACY_SESS_KEY, MIGRATE_FLAG } from '../src/db'

const legacy = {
  id: 'legacy-900',
  status: 'done',
  plannedMin: 15,
  actualSec: 900,
  date: '2026-12-02',
  startedAt: 1796170500000,
  endedAt: 1796171400000,
}
const flag = () => localStorage.getItem(MIGRATE_FLAG)
const raw = () => localStorage.getItem(LEGACY_SESS_KEY)
const seed = (rows) => localStorage.setItem(LEGACY_SESS_KEY, JSON.stringify(rows))
async function restart() {
  db.close()
  await activateAccount(null)
  await initDb()
}
beforeEach(async () => {
  await activateAccount(null)
  await initDb()
  localStorage.removeItem(MIGRATE_FLAG)
  seed([legacy])
})
afterEach(async () => {
  vi.restoreAllMocks()
  for (const id of [821, 822, null]) {
    await activateAccount(id)
    await db.delete()
  }
  await activateAccount(null)
  localStorage.removeItem(LEGACY_SESS_KEY)
  localStorage.removeItem(MIGRATE_FLAG)
})
it('中断时记录和本机收据一起回滚；重开多次只保存一次，不给登录账号', async () => {
  const source = raw()
  vi.spyOn(db.syncMeta, 'put').mockRejectedValueOnce(new Error('interrupted receipt'))
  await initDb()
  expect(flag()).toBeNull()
  expect(raw()).toBe(source)
  expect(await db.sessions.count()).toBe(0)
  expect(await db.syncMeta.count()).toBe(0)
  await restart()
  await restart()
  expect(await db.sessions.toArray()).toMatchObject([legacy])
  expect(flag()).toBe('1')
  expect(await db.outbox.count()).toBe(0)
  for (const user of [821, 822, 821]) {
    await activateAccount(user)
    await initDb()
    expect(await db.sessions.count()).toBe(0)
    expect(await db.outbox.count()).toBe(0)
    await activateAccount(null)
    await initDb()
    expect(await db.sessions.toArray()).toMatchObject([legacy])
  }
  expect(raw()).toBe(source)
})
it('一批写入第二条失败不留下半批，重新打开同时恢复两条', async () => {
  const batch = [legacy, { ...legacy, id: 'other-900' }]
  seed(batch)
  const fail = (_, row) => {
    if (row.id === 'other-900') throw new Error('disk full')
  }
  db.sessions.hook('creating', fail)
  try {
    await initDb()
  } finally {
    db.sessions.hook('creating').unsubscribe(fail)
  }
  expect(await db.sessions.count()).toBe(0)
  expect(flag()).toBeNull()
  expect(raw()).toBe(JSON.stringify(batch))
  await restart()
  expect(await db.sessions.toArray()).toMatchObject(batch)
})
it('写完记录但完成标记缺失，两个启动入口并发也只生成一个匿名 ID', async () => {
  seed([{ ...legacy, id: undefined }])
  await Promise.all([initDb(), initDb()])
  const rows = await db.sessions.toArray()
  expect(rows).toHaveLength(1)
  expect(rows[0].actualSec).toBe(900)
  localStorage.removeItem(MIGRATE_FLAG)
  await restart()
  expect(await db.sessions.toArray()).toEqual(rows)
  expect(flag()).toBe('1')
})
it('已确认的一条记录后来消失时不自动复活', async () => {
  await initDb()
  await db.sessions.delete(legacy.id)
  localStorage.removeItem(MIGRATE_FLAG)
  await restart()
  expect(await db.sessions.count()).toBe(0)
  expect(flag()).toBeNull()
  expect(raw()).toBe(JSON.stringify([legacy]))
})
it('旧版完成标记没有收据：不臆测失败，不自动恢复或认领', async () => {
  localStorage.setItem(MIGRATE_FLAG, '1')
  await restart()
  expect(flag()).toBe('1')
  expect(raw()).toBe(JSON.stringify([legacy]))
  expect(await db.sessions.count()).toBe(0)
  expect(await db.syncMeta.count()).toBe(0)
})
it.each([900, 1200])('相同 ID 的既有记录保留原值，核实时长 %s', async (actualSec) => {
  const existing = { ...legacy, mode: 'timer', actualSec, note: '原有备注' }
  await db.sessions.add(existing)
  await restart()
  expect(await db.sessions.toArray()).toEqual([existing])
  expect(flag()).toBe(actualSec === 900 ? '1' : null)
  expect(raw()).toBe(JSON.stringify([legacy]))
})
it('不可解析的源不写完成标记、保留原文', async () => {
  localStorage.setItem(LEGACY_SESS_KEY, '[')
  await initDb()
  expect(flag()).toBeNull()
  expect(raw()).toBe('[')
  expect(await db.sessions.count()).toBe(0)
})
