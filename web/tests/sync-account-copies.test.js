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
import { attachmentApi, syncApi } from '../src/api'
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

function copyFixture(type, table, id, field) {
  const row = (v) => ({ id, ...(table === 'kv' ? { key: id, syncType: type } : {}), [field]: v })
  const record = (v) => ({ ...row(v), type })
  const queue = (v) => ({
    recordId: id,
    type,
    record: record(v),
    expectedRevision: 0,
    opId: '',
    createdAt: 1,
  })
  const held = {
    id,
    type,
    expectedRevision: 0,
    localRecord: record('held'),
    serverRevision: 2,
    serverRecord: record('cloud'),
  }
  return { row, queue, held }
}

it.each(cases)(
  '%s 挂起冲突之外另有正在编辑的版本，离线改删不得替换挂起副本',
  async (type, table, id, field) => {
    const { row, queue, held } = copyFixture(type, table, id, field)
    await db.syncMeta.put({ key: 'conflict:' + id, value: held })
    syncState.pendingConflicts.push(held)
    await db[table].put(row('visible'))
    await db.outbox.add(queue('visible'))
    await writeRecord(table, row('edited'))
    db.close()
    await db.open()
    expect((await db.syncMeta.get('conflict:' + id)).value).toEqual(held)
    expect((await db.outbox.toArray()).map((r) => r.record[field])).toEqual(['edited'])
    expect(await resolveConflict(id, 'local')).toBe('copies')
    await enqueueDelete(table, id)
    db.close()
    await db.open()
    expect((await db.syncMeta.get('conflict:' + id)).value).toEqual(held)
    expect((await db.outbox.toArray()).map((r) => r.record)).toEqual([null])
    expect(await resolveConflict(id, 'cloud')).toBe('copies')
  },
)

it.each(cases)('%s 唯一待发记录也可能不是正在修改的版本', async (type, table, id, field) => {
  const { row, queue } = copyFixture(type, table, id, field)
  await db[table].put(row('visible'))
  await db.outbox.add(queue('other'))
  await writeRecord(table, row('edited'))
  db.close()
  await db.open()
  expect((await db.outbox.toArray()).map((r) => r.record[field])).toEqual(['other', 'edited'])
})

it.each(cases)(
  '%s 直接删除不匹配唯一待发副本的本地版本，保留另一份和删除操作',
  async (type, table, id, field) => {
    const { row, queue } = copyFixture(type, table, id, field)
    await db[table].put(row('visible'))
    await db.outbox.add(queue('other'))
    await enqueueDelete(table, id)
    db.close()
    await db.open()
    expect((await db.outbox.toArray()).map((r) => r.record?.[field] ?? null)).toEqual([
      'other',
      null,
    ])
  },
)

it.each(['local', 'cloud'])('挂起冲突未展示本机现有版本，不得直接选择 %s', async (choice) => {
  const id = 't-held'
  const { row, held } = copyFixture('task', 'tasks', id, 'title')
  await db.syncMeta.put({ key: 'conflict:' + id, value: held })
  syncState.pendingConflicts.push(held)
  await db.tasks.put(row('visible'))
  expect(await resolveConflict(id, choice)).toBe('copies')
  expect((await db.syncMeta.get('conflict:' + id)).value).toEqual(held)
  expect(await db.tasks.get(id)).toEqual(row('visible'))
})

it('同内容但唯一待发版本号不同，删除不改写旧的修改', async () => {
  const id = 'same-content'
  await writeRecord('mistakes', { id, content: 'same' })
  const [pending] = await db.outbox.toArray()
  await db.mistakes.update(id, { _rev: 3 })
  await enqueueDelete('mistakes', id)
  expect(await db.outbox.toArray()).toMatchObject([pending, { expectedRevision: 3, record: null }])
})

it('部分图片成功后断网重开，可以续传，且不会制造分歧副本', async () => {
  const id = 'partial'
  const upload = vi
    .spyOn(attachmentApi, 'uploadImage')
    .mockResolvedValueOnce({ key: 'one' })
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ key: 'two' })
  vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
  const commands = vi
    .spyOn(syncApi, 'commands')
    .mockImplementation(async (operationId, changes) => ({
      operationId,
      changed: changes.map((c) => ({ ...c, revision: 1 })),
    }))
  await writeRecord('mistakes', {
    id,
    content: 'before',
    images: [new Blob(['1']), new Blob(['2'])],
  })
  await syncNow()
  expect(commands).not.toHaveBeenCalled()
  db.close()
  await db.open()
  await patchRecord('mistakes', id, { content: 'after' })
  expect(await db.outbox.count()).toBe(1)
  await syncNow()
  expect(upload).toHaveBeenCalledTimes(3)
  expect(commands).toHaveBeenCalledTimes(1)
  expect(commands.mock.calls[0][1]).toMatchObject([
    { id, record: { content: 'after', images: ['one', 'two'] } },
  ])
  expect(await db.outbox.count()).toBe(0)
})

it.each(['before', 'receipt', 'conflict'])(
  '待发与显示版本分歧（%s）时，保留两份且其他记录仍可推送',
  async (when) => {
    const id = 't-delayed'
    await writeRecord('tasks', { id, title: 'queued' })
    const local = { id, title: 'visible' }
    if (when === 'before') await db.tasks.put(local)
    vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
    const commands = vi
      .spyOn(syncApi, 'commands')
      .mockImplementation(async (operationId, changes) => {
        if (changes.some((c) => c.id === id)) {
          await db.tasks.put(local)
          if (when === 'conflict')
            throw { code: 40902, data: { conflicts: [{ id, record: null, revision: 3 }] } }
        }
        return { operationId, changed: changes.map((c) => ({ ...c, revision: 2 })) }
      })
    expect(await syncNow()).toBe(false)
    expect(commands).toHaveBeenCalledTimes(when === 'before' ? 0 : 1)
    db.close()
    await db.open()
    await writeRecord('tasks', { id: 'next', title: 'ready' })
    expect(await syncNow()).toBe(false)
    expect(commands.mock.calls.at(-1)[1].map((c) => c.id)).toEqual(['next'])
    expect(await db.tasks.get('next')).toMatchObject({ _rev: 2 })
    expect(await db.tasks.get(id)).toEqual(local)
    expect(await db.outbox.toArray()).toMatchObject([{ record: { title: 'queued' } }])
    expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
  },
)

it('重复删除已排队的已同步记录，沿用原删除版本', async () => {
  const id = 'repeat'
  await db.tasks.put({ id, title: 'current', _rev: 4 })
  await enqueueDelete('tasks', id)
  const pending = await db.outbox.toArray()
  expect(pending).toMatchObject([{ record: null, expectedRevision: 4 }])
  await enqueueDelete('tasks', id)
  expect(await db.outbox.toArray()).toEqual(pending)
})

it('401 续期等待期间开始重新激活，旧请求不重发', async () => {
  const auth = useAuthStore()
  const refresh = Promise.withResolvers()
  const waiting = Promise.withResolvers()
  const commands = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, options) => {
      if (url.endsWith('/auth/refresh')) {
        waiting.resolve()
        return refresh.promise
      }
      if (url.endsWith('/sync/commands')) {
        commands.push(options.headers.Authorization)
        return new Response('{}', { status: 401 })
      }
      return response({ items: [], records: [], cursor: 0 })
    }),
  )
  await writeRecord('tasks', { id: 'retry', title: '待确认' })
  const before = await db.outbox.toArray()
  const running = syncNow()
  await waiting.promise
  auth.awaitingLocalAccount = true
  refresh.resolve(response({ access_token: 'renewed', user: { id: 31 } }))
  await running
  expect(commands).toEqual(['Bearer synthetic-a'])
  expect(await db.outbox.toArray()).toEqual(before)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeDefined()
})

it('同号重登后丢弃旧会话的补传回执，新会话仍可凭原图恢复', async () => {
  const auth = useAuthStore()
  const id = 'retry-after-relogin'
  const key = 'mistakeUpload:' + id
  const upload = vi.spyOn(attachmentApi, 'uploadImage').mockResolvedValueOnce({ key: 'expired' })
  vi.spyOn(syncApi, 'records').mockResolvedValue({ records: [], cursor: 0 })
  const commands = vi.spyOn(syncApi, 'commands').mockImplementationOnce(async (op) => {
    throw {
      status: 400,
      code: 40001,
      data: { reason: 'invalid_mistake_images', operation_id: op, record_ids: [id] },
    }
  })
  await writeRecord('mistakes', {
    id,
    answerImages: [new Blob(['original'], { type: 'image/png' })],
  })
  await syncNow()
  const pending = await db.outbox.toArray()
  expect(pending[0].retryImages).toBe(true)
  upload.mockImplementationOnce(async () => {
    auth.sessionGeneration++
    auth.accessToken = 'next-session'
    return { key: 'stale' }
  })
  expect(await syncNow()).toBe(false)
  expect(upload).toHaveBeenCalledTimes(2)
  expect(commands).toHaveBeenCalledTimes(1)
  expect(await db.outbox.toArray()).toEqual(pending)
  expect((await db.mistakes.get(id)).answerImages).toEqual(['expired'])
  expect(await (await db.syncMeta.get(key)).value[0].blob.text()).toBe('original')
  upload.mockResolvedValueOnce({ key: 'fresh' })
  commands.mockImplementationOnce(async (_, changes) => ({
    changed: changes.map(({ id, record }) => ({ id, record, revision: 1 })),
  }))
  await syncNow()
  expect((await db.mistakes.get(id)).answerImages).toEqual(['fresh'])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get(key)).toBeUndefined()
})
