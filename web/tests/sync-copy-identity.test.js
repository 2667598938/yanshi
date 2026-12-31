import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, db, localAccountScope } from '../src/db'
import { syncApi } from '../src/api'
import { useAuthStore } from '../src/stores/auth'
import {
  enqueueDelete,
  inspectLocalCopies,
  patchRecord,
  resetSyncRuntime,
  resolveConflict,
  resolveLocalCopy,
  syncNow,
  syncState,
  waitForSync,
  writeRecord,
} from '../src/sync/engine'

vi.mock('../src/api', () => ({ syncApi: { records: vi.fn(), commands: vi.fn() } }))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await activateAccount(355)
  useAuthStore().$patch({ user: { id: 355 }, accessToken: 'synthetic' })
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  syncApi.records.mockResolvedValue({ records: [] })
  syncApi.commands.mockImplementation(async (operationId, changes) => ({
    operationId,
    changed: changes.map(({ id, record }) => ({ id, record, revision: 5 })),
  }))
})
afterEach(async () => {
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

async function reopen() {
  resetSyncRuntime()
  db.close()
  await db.open()
}

const variants = [
  ['subject', 'subjects', 's', (name) => ({ name })],
  ['mistake', 'mistakes', 'm', (content) => ({ content })],
  ['task', 'tasks', 't', (title) => ({ title })],
  ['session', 'sessions', 'x', (note) => ({ note })],
  [
    'timeNode',
    'timeNodes',
    'n',
    (node_name) => ({ value: { node_name, target_date: '2027-03-01' } }),
  ],
  ['profile', 'kv', 'profile', (nickname) => ({ value: { nickname } })],
  ['preferences', 'kv', 'learning-settings', (bulletText) => ({ value: { bulletText } })],
]

for (const [type, table, id, fields] of variants) {
  const record = (text) => ({
    id,
    ...(table === 'kv' ? { key: id, syncType: type } : {}),
    ...fields(text),
  })
  const row = (text) => ({ ...record(text), _rev: 4 })
  const change = (text, version) => ({
    type,
    recordId: id,
    version,
    expectedRevision: 4,
    createdAt: 1,
    record: { ...record(text), type },
  })
  it.each(['edit', 'delete'])(
    type + ' 内容相同后离线重开再 %s，只更新原修改版本',
    async (action) => {
      await db[table].put(row('B'))
      await db.outbox.bulkAdd([change('A', 'other'), change('B', 'mine')])
      const [other, mine] = await db.outbox.toArray()
      await writeRecord(table, row('A'))
      await reopen()
      if (action === 'edit') await patchRecord(table, id, fields('C'))
      else await enqueueDelete(table, id)
      await reopen()
      expect(await db.outbox.get(other.id)).toEqual(other)
      expect(await db.outbox.get(mine.id)).toMatchObject({
        record: action === 'edit' ? { ...record('C'), type } : null,
        expectedRevision: 4,
      })
      expect(await syncNow()).toBe(false)
      expect(syncApi.commands).not.toHaveBeenCalled()
    },
  )
  it(type + ' 旧库没有当前版本证据时单独保存新修改', async () => {
    await db[table].put(row('A'))
    await db.outbox.bulkAdd([change('A', 'one'), change('A', 'two')])
    const before = await db.outbox.toArray()
    await writeRecord(table, row('C'))
    await reopen()
    const all = await db.outbox.toArray()
    expect(all.slice(0, 2)).toEqual(before)
    expect(all[2].record).toEqual({ ...record('C'), type })
  })
  it(type + ' 待发副本改成与挂起副本相同后再删除，不得改写原冲突', async () => {
    const held = {
      id,
      type,
      expectedRevision: 4,
      localRecord: change('A').record,
      serverRecord: change('cloud').record,
      serverRevision: 6,
    }
    await db.syncMeta.put({ key: 'conflict:' + id, value: held })
    await db[table].put(row('B'))
    await db.outbox.add(change('B', 'mine'))
    await writeRecord(table, row('A'))
    await reopen()
    await enqueueDelete(table, id)
    await reopen()
    expect((await db.syncMeta.get('conflict:' + id)).value).toEqual(held)
    expect(await db.outbox.toArray()).toMatchObject([{ record: null }])
    syncState.pendingConflicts.push(held)
    expect(await resolveConflict(id, 'cloud')).toBe('copies')
  })
}

it('同文副本核对标记指向实际编辑项，旧窗口的选择不能跨版本生效', async () => {
  await writeRecord('tasks', { id: 'shared', title: 'A', _rev: 4 })
  const [first] = await db.outbox.toArray()
  const id = await db.outbox.add({
    ...first,
    id: undefined,
    version: 'mine',
    record: { ...first.record, title: 'B' },
  })
  await db.tasks.update('shared', { title: 'B' })
  await patchRecord('tasks', 'shared', { title: 'A' })
  await reopen()
  const [snapshot] = await inspectLocalCopies(db)
  expect(snapshot.current).toBe(id)
  await patchRecord('tasks', 'shared', { title: 'C' })
  expect(await resolveLocalCopy(localAccountScope(), snapshot, first.id)).toBe(false)
  const [latest] = await inspectLocalCopies(db)
  expect(await resolveLocalCopy(localAccountScope(), latest, id)).toBe(true)
  await reopen()
  expect(await syncNow()).toBe(true)
  expect(await db.tasks.get('shared')).toEqual({ id: 'shared', title: 'C', _rev: 5 })
  expect(await db.outbox.count()).toBe(0)
})

it.each(['ack', 'conflict'])('同一行被未知版本替换后，旧 %s 不推进或挂起无关副本', async (kind) => {
  await writeRecord('subjects', { id: 's', name: '原始', _rev: 4 })
  const [sent] = await db.outbox.toArray()
  const other = { ...sent, version: 'other', record: { ...sent.record, name: '另一份' } }
  syncApi.commands.mockImplementationOnce(async (operationId) => {
    await db.outbox.put(other)
    await db.subjects.put({ id: 's', name: '另一份', _rev: 4 })
    const changed = [{ id: 's', revision: 5, record: sent.record }]
    if (kind === 'conflict') throw { code: 40902, data: { conflicts: changed } }
    return { operationId, changed }
  })
  await syncNow()
  await reopen()
  expect(await db.outbox.toArray()).toEqual([other])
  expect(await db.subjects.get('s')).toMatchObject({ _rev: 4, name: '另一份' })
  expect(await db.syncMeta.get('conflict:s')).toBeUndefined()
})

it('序列化相同的不同原图不能证明旧首登副本等价', async () => {
  await db.outbox.bulkAdd(
    ['x', 'y'].map((text) => ({
      recordId: 'm',
      type: 'mistake',
      expectedRevision: 0,
      opId: '',
      createdAt: 1,
      record: { id: 'm', type: 'mistake', content: '同文', images: [new Blob([text])] },
    })),
  )
  await syncNow()
  await reopen()
  const saved = await db.outbox.toArray()
  expect(await Promise.all(saved.map((item) => item.record.images[0].text()))).toEqual(['x', 'y'])
  expect(syncApi.commands).not.toHaveBeenCalled()
})

it('本机编辑标记写入中断时，分表、两份原件和基线一并回滚', async () => {
  const id = 'rollback'
  await writeRecord('subjects', { id, name: '科目二', _rev: 4 })
  const [mine] = await db.outbox.toArray()
  await db.outbox.add({
    ...mine,
    id: undefined,
    version: 'other',
    record: { ...mine.record, name: '科目一' },
  })
  const original = await db.outbox.toArray()
  function interrupt(key) {
    if (key.startsWith('editing:')) throw new Error('存储中断')
  }
  db.syncMeta.hook('creating', interrupt)
  try {
    await expect(patchRecord('subjects', id, { name: '科目一' })).rejects.toThrow('存储中断')
  } finally {
    db.syncMeta.hook('creating').unsubscribe(interrupt)
  }
  await reopen()
  expect(await db.outbox.toArray()).toEqual(original)
  expect(await db.subjects.get(id)).toEqual({ id, name: '科目二', _rev: 4 })
})

it('在途命令之后连续两次编辑，断网重开继承原回执且只追发最后的版本', async () => {
  const id = 'edits'
  await writeRecord('tasks', { id, title: '初稿', _rev: 4 })
  syncApi.commands.mockRejectedValueOnce(new Error('offline'))
  expect(await syncNow()).toBe(false)
  await patchRecord('tasks', id, { title: '第一轮' })
  await patchRecord('tasks', id, { title: '第二轮' })
  await reopen()
  syncApi.commands.mockImplementation(async (operationId, changes) => ({
    operationId,
    changed: changes.map((change) => ({ ...change, revision: change.expectedRevision + 1 })),
  }))
  await syncNow()
  await waitForSync()
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
  expect(syncApi.commands.mock.calls[2][1]).toMatchObject([
    { id, expectedRevision: 5, record: { title: '第二轮' } },
  ])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.tasks.get(id)).toEqual({ id, title: '第二轮', _rev: 6 })
})
