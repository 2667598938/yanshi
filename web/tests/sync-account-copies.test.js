import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount, activeAccountId } from '../src/db'
import { useAuthStore } from '../src/stores/auth'

import {
  syncNow,
  syncState,
  resolveConflict,
  enqueueDelete,
  patchRecord,
  writeRecord,
  resetSyncRuntime,
} from '../src/sync/engine'
import { syncApi } from '../src/api'
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  vi.stubGlobal('document', { addEventListener: vi.fn() })
  await activateAccount(31)
  const auth = useAuthStore()
  auth.user = { id: 31 }
  auth.accessToken = 'synthetic-a'
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
})
afterEach(async () => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  resetSyncRuntime()
  vi.clearAllTimers()
  await db.delete()
  await activateAccount(null)
})
const response = (data) => new Response(JSON.stringify({ code: 0, data }))
it('恢复会话与已进入的同步交叠，不得向新会话发送旧账号的数据', async () => {
  const auth = useAuthStore()
  const sent = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, options) => {
      if (url.endsWith('/auth/refresh'))
        return response({ access_token: 'synthetic-b', user: { id: 32 } })
      if (url.endsWith('/sync/commands')) {
        sent.push({
          usesB: options.headers.Authorization === 'Bearer synthetic-b',
          dbOwner: activeAccountId(),
          title: JSON.parse(options.body).changes[0].record.title,
        })
        throw new Error('stop at local probe')
      }
      return response({ records: [], cursor: 0 })
    }),
  )
  await writeRecord('tasks', { id: 'task-A', title: 'A-only' })
  const running = syncNow()
  expect(await auth.restore()).toBe(true)
  await running
  expect(sent.filter((s) => s.usesB)).toEqual([])
  expect((await db.outbox.toArray()).map((row) => row.record.title)).toEqual(['A-only'])
})
it.each(['cloud', 'local'])('选 %s 不能覆盖弹窗打开后新增的其他记录副本', async (choice) => {
  const id = 'mk-hold'
  await writeRecord('mistakes', { id, content: 'presented' })
  vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
  vi.spyOn(syncApi, 'commands').mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id, revision: 3, record: { id, type: 'mistake', content: 'cloud' } }] },
  })
  await syncNow()
  expect(syncState.pendingConflicts[0].localRecord.content).toBe('presented')
  await db.outbox.add({
    recordId: id,
    type: 'mistake',
    expectedRevision: 0,
    record: { id, type: 'mistake', content: 'unseen' },
    opId: '',
    createdAt: 1,
  })
  expect(await resolveConflict(id, choice)).toBe('copies')
  expect((await db.syncMeta.get('conflict:' + id)).value.localRecord.content).toBe('presented')
  db.close()
  await db.open()
  const values = (await db.outbox.toArray()).map((v) => v.record?.content)
  expect(values).toContain('unseen')
})
it('同内容且预期版本不同的副本按当前版本更新', async () => {
  const id = 'versioned'
  await db.subjects.put({ id, name: 'same', _rev: 2 })
  await db.outbox.bulkAdd(
    [1, 2].map((expectedRevision) => ({
      type: 'subject',
      recordId: id,
      record: { type: 'subject', id, name: 'same' },
      createdAt: expectedRevision,
      opId: '',
      version: 'v' + expectedRevision,
      expectedRevision,
    })),
  )
  await patchRecord('subjects', id, { name: 'edited' })
  expect((await db.outbox.toArray()).map((r) => [r.expectedRevision, r.record.name])).toEqual([
    [1, 'same'],
    [2, 'edited'],
  ])
})
const cases = [
  ['subject', 'subjects', 's', 'name'],
  ['mistake', 'mistakes', 'm', 'content'],
  ['task', 'tasks', 't', 'title'],
  ['session', 'sessions', 'x', 'note'],
  ['timeNode', 'timeNodes', 'n', 'value'],
  ['preferences', 'kv', 'learning-settings', 'value'],
  ['profile', 'kv', 'profile', 'value'],
]
it.each(cases)('%s 断网重开后保留分歧副本，改删只触及当前版本', async (type, table, id, field) => {
  const row = (v) => ({ id, ...(table === 'kv' ? { key: id, syncType: type } : {}), [field]: v })
  await db[table].put(row('B'))
  await db.outbox.bulkAdd(
    ['A', 'B'].map((v, i) => ({
      recordId: id,
      type,
      record: { ...row(v), type },
      createdAt: i + 1,
      opId: '',
      expectedRevision: 0,
    })),
  )
  await writeRecord(table, row('C'))
  db.close()
  await db.open()
  const values = async () => (await db.outbox.toArray()).map((r) => r.record?.[field] ?? null)
  expect(await values()).toEqual(['A', 'C'])
  await enqueueDelete(table, id)
  db.close()
  await db.open()
  expect(await values()).toEqual(['A', null])
  expect((await db.outbox.toArray())[1].type).toBe(type)
})

it.each(cases)('%s 旧回执到达时两份不同内容的副本均保留', async (type, table, id, field) => {
  const row = (v) => ({
    id,
    ...(table === 'kv' ? { key: id, syncType: type } : {}),
    [field]: table === 'kv' ? { nickname: v } : v,
  })
  const item = (v) => ({
    recordId: id,
    type,
    record: { ...row(v), type },
    createdAt: 1,
    opId: '',
    expectedRevision: 0,
  })
  await db[table].put(row('B'))
  const items = [item('A'), item('B')]
  await db.outbox.bulkAdd(items, { allKeys: true })
  const sent = (await db.outbox.toArray())[0]
  await db.syncMeta.put({
    key: 'pendingLearningCommand',
    value: { operationId: 'old-op', items: [sent] },
  })
  vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
  vi.spyOn(syncApi, 'commands').mockResolvedValue({
    operationId: 'old-op',
    changed: [{ id, record: sent.record, revision: 1 }],
  })
  expect(await syncNow()).toBe(false)
  db.close()
  await db.open()
  expect((await db.outbox.toArray()).map((r) => r.record)).toEqual(items.map((r) => r.record))
})
it('上个版本的持久回执与唯一剩余旧副本无法匹配时，保留新副本', async () => {
  const id = 'm-old-ack'
  const row = (content) => ({ id, content })
  const item = (content) => ({
    recordId: id,
    type: 'mistake',
    record: { ...row(content), type: 'mistake' },
    createdAt: 1,
    opId: '',
    expectedRevision: 0,
  })
  await db.mistakes.put(row('B'))
  const sent = { ...item('A'), id: 1 }
  await db.outbox.add({ ...item('B'), id: 2 })
  await db.syncMeta.put({
    key: 'pendingLearningCommand',
    value: { operationId: 'old-op', items: [sent] },
  })
  vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
  vi.spyOn(syncApi, 'commands').mockResolvedValue({
    operationId: 'old-op',
    changed: [{ id, record: sent.record, revision: 1 }],
  })
  await syncNow()
  db.close()
  await db.open()
  expect.soft((await db.mistakes.get(id)).content).toBe('B')
  expect.soft((await db.outbox.toArray()).map((r) => r.record?.content)).toContain('B')
})
it('拉取一开始会话被恢复，不能把另一个账号的云端数据写入当前库', async () => {
  const auth = useAuthStore()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, options) => {
      if (url.endsWith('/auth/refresh'))
        return response({ access_token: 'synthetic-b', user: { id: 32 } })
      if (url.includes('/sync/records') && options.headers.Authorization === 'Bearer synthetic-b')
        return response({
          records: [
            {
              id: 'b-confidential',
              revision: 1,
              record: { id: 'b-confidential', type: 'task', title: 'B' },
            },
          ],
          cursor: 1,
        })
      return response({ records: [], cursor: 0 })
    }),
  )
  const running = syncNow()
  await auth.restore()
  await running
  expect(activeAccountId()).toBe(31)
  expect(await db.tasks.get('b-confidential')).toBeUndefined()
})
