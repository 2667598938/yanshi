import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db } from '../src/db'
import { attachmentApi, syncApi } from '../src/api'
import {
  writeRecord,
  patchRecord,
  enqueueDelete,
  syncNow,
  waitForSync,
  syncState,
  resetSyncRuntime,
  initSyncForUser,
  resolveConflict,
} from '../src/sync/engine'

vi.mock('../src/api', () => ({
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: true }) }))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))
const ack = (changes) => ({
  changed: changes.map((item) => ({
    id: item.id,
    record: item.record,
    revision: item.expectedRevision + 1,
  })),
})
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  vi.stubGlobal('document', { addEventListener: vi.fn() })
  await db.open()
  syncApi.records.mockResolvedValue({ records: [], cursor: 0 })
  syncApi.commands.mockImplementation(async (_id, changes) => ack(changes))
})
afterEach(async () => {
  resetSyncRuntime()
  vi.clearAllTimers()
  await db.delete()
})

it('响应丢失后使用同一个持久化 operationId 和相同命令重试', async () => {
  await writeRecord('tasks', { id: 't', title: 'pending' }, { create: true })
  syncApi.commands.mockRejectedValueOnce(new Error('response lost'))
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  expect(await syncNow()).toBe(false)
  const pending = await db.syncMeta.get('pendingLearningCommand')
  expect(pending.value.operationId).toBe(syncApi.commands.mock.calls[0][0])
  resetSyncRuntime()
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})

it('请求期间再次编辑，旧响应不覆盖新内容或删除新队列，并正确 rebase', async () => {
  await writeRecord('tasks', { id: 't', title: 'old' }, { create: true })
  let release
  syncApi.commands.mockImplementationOnce(
    (_id, changes) =>
      new Promise((resolve) => {
        release = () => resolve(ack(changes))
      }),
  )
  const running = syncNow()
  await vi.waitFor(() => expect(release).toBeTypeOf('function'))
  await patchRecord('tasks', 't', { title: 'latest' })
  release()
  await running
  expect(await db.tasks.get('t')).toMatchObject({ title: 'latest', _rev: 1 })
  const pending = await db.outbox.where('recordId').equals('t').first()
  expect(pending).toMatchObject({ expectedRevision: 1, record: { title: 'latest' } })
  await syncNow()
  expect(await db.tasks.get('t')).toMatchObject({ title: 'latest', _rev: 2 })
  expect(await db.outbox.count()).toBe(0)
})

it('首次上传尚未返回时删除，仍发送基于已确认版本的墓碑', async () => {
  await writeRecord('tasks', { id: 't', title: 'delete during request' }, { create: true })
  let release
  syncApi.commands.mockImplementationOnce(
    (_id, changes) =>
      new Promise((resolve) => {
        release = () => resolve(ack(changes))
      }),
  )
  const running = syncNow()
  await vi.waitFor(() => expect(release).toBeTypeOf('function'))
  await enqueueDelete('tasks', 't')
  release()
  await running
  expect(await db.tasks.get('t')).toBeUndefined()
  expect(await db.outbox.where('recordId').equals('t').first()).toMatchObject({
    expectedRevision: 1,
    record: null,
  })
  await syncNow()
  expect(syncApi.commands.mock.calls[1][1][0]).toMatchObject({
    id: 't',
    expectedRevision: 1,
    record: null,
  })
  expect(await db.outbox.count()).toBe(0)
})

it('冲突在刷新后仍保留，等待裁决时不会被云端覆盖', async () => {
  await writeRecord('tasks', { id: 't', title: 'local' }, { create: true })
  const cloud = { id: 't', type: 'task', title: 'cloud' }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id: 't', revision: 2, record: cloud }] },
  })
  syncApi.records.mockResolvedValue({
    records: [{ id: 't', revision: 2, record: cloud }],
    cursor: 2,
  })
  await syncNow()
  expect(syncState.pendingConflicts).toHaveLength(1)
  expect((await db.tasks.get('t')).title).toBe('local')
  resetSyncRuntime()
  await initSyncForUser()
  expect(syncState.pendingConflicts).toHaveLength(1)
  expect((await db.tasks.get('t')).title).toBe('local')
  await resolveConflict('t', 'cloud')
  expect((await db.tasks.get('t')).title).toBe('cloud')
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('conflict:t')).toBeUndefined()
})

it('冲突挂起后继续编辑，选择本机时保留最新本机内容', async () => {
  await writeRecord('tasks', { id: 't', title: 'local' }, { create: true })
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: {
      conflicts: [{ id: 't', revision: 3, record: { id: 't', type: 'task', title: 'cloud' } }],
    },
  })
  await syncNow()
  await patchRecord('tasks', 't', { title: 'newest local' })
  expect(await db.outbox.count()).toBe(0)
  await resolveConflict('t', 'local')
  expect(await db.outbox.where('recordId').equals('t').first()).toMatchObject({
    expectedRevision: 3,
    record: { title: 'newest local' },
  })
  await syncNow()
  expect(await db.tasks.get('t')).toMatchObject({ title: 'newest local', _rev: 4 })
})

it('使用服务端游标增量拉取，并应用删除墓碑', async () => {
  await db.tasks.put({ id: 't', title: 'remove', _rev: 1 })
  await db.syncMeta.put({ key: 'pullCursor', value: 12 })
  syncApi.records.mockResolvedValue({
    records: [{ id: 't', record: null, revision: 2 }],
    cursor: 15,
  })
  await syncNow()
  expect(syncApi.records).toHaveBeenCalledWith({ since: 12 })
  expect(await db.tasks.get('t')).toBeUndefined()
  expect((await db.syncMeta.get('pullCursor')).value).toBe(15)
})

it('大量待处理社区草稿不会挡住后面的学习记录同步', async () => {
  await db.outbox.bulkAdd(
    Array.from({ length: 201 }, (_, i) => ({
      recordId: `post-pending-${i}`,
      type: 'post',
      record: { content: 'draft' },
      createdAt: i,
    })),
  )
  await writeRecord('tasks', { id: 'task-after-posts', title: 'still sync' })
  await syncNow()
  expect(syncApi.commands).toHaveBeenCalled()
  expect(syncApi.commands.mock.calls[0][1].some((change) => change.id === 'task-after-posts')).toBe(
    true,
  )
})

it('另一页面已保存更新版本时，迟到的云端删除不能删除新任务或回退游标', async () => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 12 },
  ])
  await db.tasks.put({ id: 't', title: '原任务', _rev: 1 })
  syncApi.records.mockImplementationOnce(async () => {
    // 在旧窗口等待网络时，另一窗口已经同步删除后重新创建的任务。
    await db.tasks.put({ id: 't', title: '新任务', _rev: 3 })
    await db.syncMeta.put({ key: 'pullCursor', value: 16 })
    return { records: [{ id: 't', record: null, revision: 2 }], cursor: 14 }
  })
  expect(await syncNow()).toBe(true)
  expect(await db.tasks.get('t')).toMatchObject({ title: '新任务', _rev: 3 })
  expect((await db.syncMeta.get('pullCursor')).value).toBe(16)
})

it('本机刚收到的提交回执比删除记录新，仍可合并同页其他变化', async () => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 10 },
  ])
  await db.tasks.bulkPut([
    { id: 'keep', title: '另一页面刚提交', _rev: 4 },
    { id: 'remove', title: '旧任务', _rev: 1 },
  ])
  syncApi.records.mockResolvedValueOnce({
    records: [
      { id: 'keep', revision: 3, record: null },
      { id: 'remove', revision: 2, record: null },
      { id: 'other', revision: 1, record: { id: 'other', type: 'task', title: '云端新增' } },
    ],
    cursor: 13,
  })
  expect(await syncNow()).toBe(true)
  expect(await db.tasks.get('keep')).toMatchObject({ _rev: 4 })
  expect(await db.tasks.get('remove')).toBeUndefined()
  expect(await db.tasks.get('other')).toMatchObject({ title: '云端新增', _rev: 1 })
  expect((await db.syncMeta.get('pullCursor')).value).toBe(13)
})

it('另一页面已挂起冲突时，即使内存中没有提示也不能覆盖待裁决内容', async () => {
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.put({ id: 't', title: '本机离线修改', _rev: 1 })
  const cloud = { id: 't', type: 'task', title: '设备二的修改' }
  syncApi.records.mockImplementationOnce(async () => {
    await db.syncMeta.put({
      key: 'conflict:t',
      value: { id: 't', type: 'task', serverRecord: cloud, serverRevision: 2 },
    })
    return { records: [{ id: 't', record: cloud, revision: 2 }], cursor: 20 }
  })
  expect(await syncNow()).toBe(true)
  expect((await db.tasks.get('t')).title).toBe('本机离线修改')
  expect((await db.syncMeta.get('conflict:t')).value.serverRecord).toEqual(cloud)
})

it('同一页中途写入失败时，不留下半页学习数据或推进游标', async () => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 3 },
  ])
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  syncApi.records.mockResolvedValueOnce({
    records: [
      { id: 't', revision: 2, record: { id: 't', type: 'task', title: '新标题' } },
      { id: 'bad', revision: 2, record: { type: 'task', title: '缺少主键' } },
    ],
    cursor: 5,
  })
  expect(await syncNow()).toBe(false)
  expect((await db.syncMeta.get('pullCursor')).value).toBe(3)
  expect(await db.tasks.get('t')).toBeUndefined()
  warn.mockRestore()
})

it('其他窗口已采用云端版本，旧冲突弹窗不能重发过期的本机选择', async () => {
  await writeRecord('tasks', { id: 't', title: '本机待确认' }, { create: true })
  const cloud = { id: 't', type: 'task', title: '已选云端版' }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id: 't', revision: 2, record: cloud }] },
  })
  await syncNow()
  expect(syncState.pendingConflicts).toHaveLength(1)
  await db.transaction('rw', db.tasks, db.syncMeta, async () => {
    await db.tasks.put({ id: 't', title: cloud.title, _rev: 2 })
    await db.syncMeta.delete('conflict:t')
  })
  await resolveConflict('t', 'local')
  expect(await db.outbox.count()).toBe(0)
  expect(await db.tasks.get('t')).toMatchObject({ title: cloud.title, _rev: 2 })
  expect(syncState.pendingConflicts).toHaveLength(0)
})

it('另一窗口未加载冲突提示时，编辑仍更新待确认的本机版本', async () => {
  await writeRecord('tasks', { id: 't', title: '本机' }, { create: true })
  const cloud = { id: 't', type: 'task', title: '云端' }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id: 't', revision: 2, record: cloud }] },
  })
  await syncNow()
  resetSyncRuntime()
  await patchRecord('tasks', 't', { title: '本机新标题' })
  expect(await db.outbox.count()).toBe(0)
  expect((await db.syncMeta.get('conflict:t')).value.localRecord.title).toBe('本机新标题')
  expect(syncState.pendingConflicts[0].localRecord.title).toBe('本机新标题')
  await resolveConflict('t', 'local')
  expect(await db.outbox.toArray()).toMatchObject([
    { expectedRevision: 2, record: { title: '本机新标题' } },
  ])
})

it('选择用云端前若另一窗口又编辑了本机版本，必须先展示改动再确认', async () => {
  await writeRecord('tasks', { id: 't', title: '本机旧版' }, { create: true })
  const cloud = { id: 't', type: 'task', title: '云端' }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id: 't', revision: 2, record: cloud }] },
  })
  await syncNow()
  const fresh = { id: 't', title: '另一窗口新标题' }
  await db.tasks.put(fresh)
  const stored = await db.syncMeta.get('conflict:t')
  stored.value.localRecord = { ...fresh, type: 'task' }
  await db.syncMeta.put(stored)
  expect(await resolveConflict('t', 'cloud')).toBe('changed')
  expect(await db.tasks.get('t')).toEqual(fresh)
  expect(syncState.pendingConflicts[0].localRecord.title).toBe(fresh.title)
  await resolveConflict('t', 'cloud')
  expect((await db.tasks.get('t')).title).toBe('云端')
  expect(syncState.pendingConflicts).toHaveLength(0)
})

// Another tab can finish a shared replay, edit again and persist a different
// batch while the first tab is still waiting for the old HTTP response.
it.each(['success', 'conflict', 'reused', 'invalid'])(
  '迟到的 %s 回执不能改写另一窗口已保存的新批次或基准版本',
  async (kind) => {
    const id = 'two-tabs'
    const table = kind === 'invalid' ? 'sessions' : 'tasks'
    const type = kind === 'invalid' ? 'session' : 'task'
    const record = { id, title: '已更新', actualSec: 600 }
    const key = 'pendingLearningCommand'
    await writeRecord(table, { ...record, title: '原始' }, { create: true })
    let newer
    syncApi.commands.mockImplementationOnce(async (operationId, changes) => {
      const first = (await db.syncMeta.get(key)).value
      expect(first.operationId).toBe(operationId)
      const item = {
        ...first.items[0],
        version: 'version-2',
        expectedRevision: 7,
        record: { ...record, type },
      }
      newer = { operationId: 'op-new', items: [item] }
      await db.transaction('rw', db[table], db.syncMeta, db.outbox, async () => {
        await db[table].put({ ...record, _rev: 7 })
        await db.outbox.put(item)
        await db.syncMeta.put({ key, value: newer })
      })
      if (kind === 'conflict')
        throw { code: 40902, data: { conflicts: [{ id, revision: 2, record: null }] } }
      if (kind === 'reused') throw { code: 40903 }
      if (kind === 'invalid') throw { code: 42201, message: '旧批次', data: { record_id: id } }
      return ack(changes)
    })
    await syncNow()
    await waitForSync()
    expect((await db.syncMeta.get(key))?.value).toEqual(newer)
    expect(await db.outbox.toArray()).toEqual(newer.items)
    expect(await db[table].get(id)).toEqual({ ...record, _rev: 7 })
    expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
    expect(syncState.pendingConflicts).toEqual([])
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls.at(-1)[0]).toBe('op-new')
    expect(await db[table].get(id)).toMatchObject({ title: record.title, _rev: 8 })
    expect(await db.syncMeta.get(key)).toBeUndefined()
  },
)

it('学习批次不能只因回复数量相等就确认重复的记录编号', async () => {
  await writeRecord('tasks', { id: 'first', title: '第一条' }, { create: true })
  await writeRecord('tasks', { id: 'second', title: '第二条' }, { create: true })
  syncApi.commands.mockImplementationOnce(async (_id, changes) => {
    const [first] = ack(changes).changed
    return { changed: [first, first] }
  })
  expect(await syncNow()).toBe(false)
  const first = syncApi.commands.mock.calls.at(-1)
  expect((await db.syncMeta.get('pendingLearningCommand')).value.operationId).toBe(first[0])
  expect(await db.outbox.count()).toBe(2)
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls.at(-1)).toEqual(first)
  expect(await db.outbox.count()).toBe(0)
})

it('收到其他批次的完整回执时仍保留原始命令', async () => {
  await writeRecord('tasks', { id: 'receipt-task', title: '不可错认' }, { create: true })
  syncApi.commands.mockImplementationOnce(async (_op, changes) => ({
    ...ack(changes),
    operationId: 'unrelated',
  }))
  expect(await syncNow()).toBe(false)
  const first = syncApi.commands.mock.calls.at(-1)
  expect((await db.syncMeta.get('pendingLearningCommand')).value.operationId).toBe(first[0])
  expect(await db.outbox.count()).toBe(1)
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls.at(-1)).toEqual(first)
  expect(await db.outbox.count()).toBe(0)
})

it('两个同步实例同时首次发送，只使用同一份持久化的命令', async () => {
  const other = await import('../src/sync/engine.js?second-window')
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.syncMeta.put({ key: 'legacy:mistake-recovery:v1', value: 1 })
  await writeRecord('tasks', { id: 'shared-task', title: '一次操作' }, { create: true })
  const sent = []
  const gate = Promise.withResolvers()
  const request = async (id, changes) => {
    sent.push([id, changes])
    await gate.promise
    return { operationId: id, ...ack(changes) }
  }
  syncApi.commands.mockImplementationOnce(request).mockImplementationOnce(request)
  const running = [syncNow(), other.syncNow()]
  try {
    await vi.waitFor(() => expect(sent.length).toBe(2))
    expect(sent[0]).toEqual(sent[1])
    expect((await db.syncMeta.get('pendingLearningCommand')).value.operationId).toBe(sent[0][0])
  } finally {
    gate.resolve()
    await Promise.all(running)
    other.resetSyncRuntime()
  }
  expect(await db.outbox.count()).toBe(0)
  expect((await db.tasks.get('shared-task'))._rev).toBe(1)
})

it('前 200 条错题在等图片补传时也能同步后面的任务', async () => {
  syncApi.commands.mockClear()
  attachmentApi.uploadImage.mockRejectedValueOnce(new Error('offline'))
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'legacy:mistake-recovery:v1', value: 1 },
  ])
  const ids = Array.from({ length: 200 }, (_, i) => 'photo-' + i)
  await db.mistakes.bulkPut(ids.map((id) => ({ id, images: [new Blob(['waiting'])] })))
  await db.outbox.bulkAdd(
    ids.map((id, i) => ({
      recordId: id,
      type: 'mistake',
      record: { id, type: 'mistake', images: [] },
      createdAt: i,
      expectedRevision: 0,
      version: 'v1',
    })),
  )
  await writeRecord('tasks', { id: 'later', title: '图片后面的任务' }, { create: true })
  await syncNow()
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect(syncApi.commands.mock.calls[0][1].map((change) => change.id)).toEqual(['later'])
  expect(await db.outbox.count()).toBe(200)
  expect((await db.mistakes.get(ids[0])).images[0]).toBeInstanceOf(Blob)
  expect(await db.tasks.get('later')).toMatchObject({ _rev: 1 })
})

it.each(['missing', 'different', 'delete', 'type', 'revision'])(
  '确认记录 %s 与原命令不符时不删除本地内容',
  async (kind) => {
    await writeRecord('tasks', { id: 'target', title: '保留我', _rev: 5 }, { create: true })
    syncApi.commands.mockImplementationOnce(async (operationId, changes) => {
      const [row] = ack(changes).changed
      if (kind === 'missing') delete row.record
      if (kind === 'different') row.record = { ...row.record, id: 'other' }
      if (kind === 'delete') row.record = null
      if (kind === 'type') row.record = { ...row.record, type: 'mistake' }
      if (kind === 'revision') row.revision = 4
      return { operationId, changed: [row] }
    })
    expect(await syncNow()).toBe(false)
    const first = syncApi.commands.mock.calls.at(-1)
    expect(await db.tasks.get('target')).toMatchObject({ title: '保留我', _rev: 5 })
    expect(await db.tasks.get('other')).toBeUndefined()
    expect(await db.mistakes.count()).toBe(0)
    expect(await db.outbox.count()).toBe(1)
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls.at(-1)).toEqual(first)
    expect((await db.tasks.get('target'))._rev).toBe(6)
  },
)

it('批次最多 200 条，下一批仍能提交剩余内容', async () => {
  const items = Array.from({ length: 201 }, (_, i) => ({ id: `block-${i}`, title: '本机任务' }))
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.bulkPut(items)
  await db.outbox.bulkAdd(
    items.map((record, i) => ({
      recordId: record.id,
      type: 'task',
      record: { ...record, type: 'task' },
      version: 'v1',
      createdAt: i,
      expectedRevision: 0,
    })),
  )
  syncApi.commands.mockClear()
  await syncNow()
  await syncNow()
  expect(syncApi.commands.mock.calls.map(([, rows]) => rows.length)).toEqual([200, 1])
  expect(await db.outbox.count()).toBe(0)
})

it('释放批次时写入失败，冲突和待发记录随事务一起回滚，原操作仍能重试', async () => {
  const id = 'rollback'
  await writeRecord('tasks', { id, title: '保留本机' }, { create: true })
  const before = await db.outbox.toArray()
  const conflict = { code: 40902, data: { conflicts: [{ id, revision: 2, record: null }] } }
  syncApi.commands.mockRejectedValueOnce(conflict).mockRejectedValueOnce(conflict)
  const fail = (key) => {
    if (key === 'pendingLearningCommand') throw new Error('模拟回执写入中断')
  }
  db.syncMeta.hook('deleting', fail)
  try {
    expect(await syncNow()).toBe(false)
    expect(await db.outbox.toArray()).toEqual(before)
    expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
    expect(syncState.pendingConflicts).toHaveLength(0)
    expect((await db.tasks.get(id)).title).toBe('保留本机')
  } finally {
    db.syncMeta.hook('deleting').unsubscribe(fail)
  }
  const first = syncApi.commands.mock.calls.at(-1)
  expect((await db.syncMeta.get('pendingLearningCommand')).value.operationId).toBe(first[0])
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls.at(-1)).toEqual(first)
  expect(syncState.pendingConflicts).toHaveLength(1)
  expect((await db.syncMeta.get('conflict:' + id)).value.localRecord.title).toBe('保留本机')
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})
