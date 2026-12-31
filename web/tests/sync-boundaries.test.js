import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount, currentKey, localAccountScope } from '../src/db'
import { attachmentApi, syncApi } from '../src/api'
import {
  inspectLocalCopies,
  resolveLocalCopy,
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
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true, accessToken: 'synthetic', user: { id: 31 } }),
}))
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
  await activateAccount(31)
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

const invalidImages = (operationId, ids) => ({
  status: 400,
  code: 40001,
  data: { reason: 'invalid_mistake_images', operation_id: operationId, record_ids: ids },
})

it('错题图片失效只隔离受影响的记录，同批任务和正常错题继续同步', async () => {
  const broken = ['a', 'b', 'c', 'd']
  for (const id of broken) await writeRecord('mistakes', { id, images: ['gone'] })
  await writeRecord('tasks', { id: 't', title: '保留' })
  await writeRecord('mistakes', { id: 'ok', images: ['valid'] })
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, broken)
  })
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(2)
  const [first, retry] = syncApi.commands.mock.calls
  expect(first[1]).toHaveLength(6)
  expect(retry[0]).not.toBe(first[0])
  expect(retry[1].map((c) => c.id).sort()).toEqual(['ok', 't'])
  expect((await db.tasks.get('t'))._rev).toBe(1)
  expect((await db.mistakes.get('ok'))._rev).toBe(1)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(await db.outbox.orderBy('recordId').keys()).toEqual(broken)
  for (const id of broken) expect((await db.mistakes.get(id)).images).toEqual(['gone'])
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(2)
})

it('替换失效解析图后重开本机库，自动补传新图并同步，不重放旧图', async () => {
  await writeRecord('mistakes', { id: 'm', answerImages: ['gone'], _rev: 3 })
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, ['m'])
  })
  expect(await syncNow()).toBe(false)
  await patchRecord('mistakes', 'm', { answerImages: [new Blob(['replacement'])] })
  resetSyncRuntime()
  db.close()
  await db.open()
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'replacement.jpg' })
  await initSyncForUser()
  expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(1)
  const [first, retry] = syncApi.commands.mock.calls
  expect(retry[0]).not.toBe(first[0])
  expect(retry[1]).toMatchObject([
    { id: 'm', expectedRevision: 3, record: { answerImages: ['replacement.jpg'] } },
  ])
  expect(await db.mistakes.get('m')).toMatchObject({ _rev: 4, answerImages: ['replacement.jpg'] })
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})

it('旧版命令丢失响应后先原样重放，迟到的图片拒绝不隔离已修正的新版', async () => {
  await writeRecord('mistakes', { id: 'm', images: ['gone'] })
  syncApi.commands.mockRejectedValueOnce(new Error('offline'))
  expect(await syncNow()).toBe(false)
  await patchRecord('mistakes', 'm', { images: [] })
  resetSyncRuntime()
  db.close()
  await db.open()
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, ['m'])
  })
  expect(await syncNow()).toBe(true)
  const [first, replay, corrected] = syncApi.commands.mock.calls
  expect(replay).toEqual(first)
  expect(corrected[0]).not.toBe(first[0])
  expect(corrected[1][0].record.images).toEqual([])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.mistakes.get('m')).toMatchObject({ _rev: 1, images: [] })
})

it.each(['generic', 'operation', 'unrelated', 'task', 'empty', 'noImage', 'duplicate'])(
  '图片拒绝无法对应原命令时不拆分批次 %s',
  async (kind) => {
    await writeRecord('mistakes', { id: 'm', images: ['photo'] })
    await writeRecord('tasks', { id: 't', title: '保留' })
    if (kind === 'noImage') await patchRecord('mistakes', 'm', { images: [] })
    syncApi.commands.mockImplementationOnce(async (op) => {
      const ids = { unrelated: ['m', 'unknown'], task: ['t'], empty: [], duplicate: ['m', 'm'] }
      const error = invalidImages(kind === 'operation' ? 'other' : op, ids[kind] ?? ['m'])
      if (kind === 'generic') error.data = null
      throw error
    })
    expect(await syncNow()).toBe(false)
    const first = syncApi.commands.mock.calls[0]
    expect((await db.syncMeta.get('pendingLearningCommand')).value.operationId).toBe(first[0])
    expect(await db.outbox.count()).toBe(2)
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[1]).toEqual(first)
  },
)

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

const pulledTask = (id, revision) => ({
  id,
  revision,
  record: { id, type: 'task', title: '来自云端' },
})

it.each([
  ['缺少记录数组', { cursor: 12 }],
  ['空值记录数组', { cursor: 12, records: null }],
  ['无效游标', { cursor: -1, records: [] }],
  ['非整数游标', { cursor: 12.5, records: [] }],
  ['错误分页标记', { cursor: 12, records: [], hasMore: 'false' }],
  ['分页没有游标', { records: [pulledTask('a', 1)], hasMore: true }],
  ['分页原地重复', { cursor: 10, records: [pulledTask('a', 1)], hasMore: true }],
  ['分页向后倒退', { cursor: 8, records: [pulledTask('a', 1)], hasMore: true }],
])('拉取响应%s时保留原游标，不继续请求下一页', async (_name, page) => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 10 },
  ])
  syncApi.records.mockResolvedValueOnce(page)
  const outcome = await syncNow()
  await waitForSync()
  expect(outcome).toBe(false)
  expect(syncApi.records).toHaveBeenCalledTimes(1)
  expect((await db.syncMeta.get('pullCursor')).value).toBe(10)
  expect(await db.syncMeta.get('lastPullAt')).toBeUndefined()
  expect(await db.tasks.count()).toBe(0)
})

it.each([
  ['遗漏正文', { id: 'b', revision: 3 }],
  ['空字符串冒充删除', { id: 'b', revision: 3, record: '' }],
  ['正文编号不符', { ...pulledTask('other', 3), id: 'b' }],
  ['缺少类型', { id: 'b', revision: 3, record: { id: 'b' } }],
  ['版本不合法', pulledTask('b', '3')],
  ['版本为零', pulledTask('b', 0)],
  ['编号重复', pulledTask('a', 4)],
])('增量页%s时不写入半页、不误删，重试仍从上个游标开始', async (_name, bad) => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 10 },
  ])
  const local = { id: 'b', title: '保留本机', _rev: 2 }
  await db.tasks.add(local)
  syncApi.records.mockResolvedValueOnce({ records: [pulledTask('a', 1), bad], cursor: 12 })
  expect(await syncNow()).toBe(false)
  expect(await db.tasks.toArray()).toEqual([local])
  expect((await db.syncMeta.get('pullCursor')).value).toBe(10)
  syncApi.records.mockResolvedValueOnce({
    records: [pulledTask('a', 1), { id: 'b', revision: 3, record: null }],
    cursor: 12,
  })
  expect(await syncNow()).toBe(true)
  expect(syncApi.records).toHaveBeenLastCalledWith({ since: 10 })
  expect(await db.tasks.toArray()).toEqual([{ id: 'a', title: '来自云端', _rev: 1 }])
  expect((await db.syncMeta.get('pullCursor')).value).toBe(12)
})

it('服务器从备份恢复后完整快照的较小游标仍然生效，兼容院校关系', async () => {
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 999 },
  ])
  syncApi.records.mockResolvedValueOnce({
    records: [
      pulledTask('a', 1),
      { id: 'u', revision: 2, record: { id: 'u', type: 'userSchool' } },
    ],
    cursor: 4,
    hasMore: false,
  })
  expect(await syncNow()).toBe(true)
  expect((await db.syncMeta.get('pullCursor')).value).toBe(4)
  expect((await db.tasks.get('a'))._rev).toBe(1)
})

it('首登缺少记录时不宣告初始化完成，也不把本机默认数据推上云端', async () => {
  await db.tasks.add({ id: 't', title: '预置任务' })
  syncApi.records.mockResolvedValueOnce({ cursor: 8 })
  expect(await syncNow()).toBe(false)
  expect(await db.syncMeta.get('bootstrapDone')).toBeUndefined()
  expect(await db.syncMeta.get('pullCursor')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
  expect(syncApi.commands).not.toHaveBeenCalled()
})

it.each(['edit', 'delete'])('补查云端期间的 %s 不继承旧计时的校验失败', async (action) => {
  const id = 'session-under-review'
  const corrected = { startedAt: 1767225600000, endedAt: 1767226200000, actualSec: 600 }
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('sessions', { id, mode: 'stopwatch', status: 'done', actualSec: 300, _rev: 2 })
  await writeRecord('tasks', { id: 'other', title: '一同发送' })
  syncApi.commands.mockRejectedValueOnce({
    code: 42201,
    data: { record_id: id },
    message: '缺少起止时间',
  })
  syncApi.records.mockImplementationOnce(async () => {
    if (action === 'edit') await patchRecord('sessions', id, corrected)
    else await enqueueDelete('sessions', id)
    return { records: [], cursor: 0 }
  })
  expect(await syncNow()).toBe(true)
  await waitForSync()
  expect(syncState.pendingConflicts).toEqual([])
  expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
  const [first, second] = syncApi.commands.mock.calls
  expect(second[0]).not.toBe(first[0])
  expect(second[1].find((change) => change.id === id)).toMatchObject({
    expectedRevision: 2,
    record: action === 'edit' ? corrected : null,
  })
  const session = await db.sessions.get(id)
  if (action === 'edit') {
    expect(session).toMatchObject({ ...corrected, _rev: 3 })
    expect(session).not.toHaveProperty('validation_issue')
  } else expect(session).toBeUndefined()
  expect(await db.tasks.get('other')).toMatchObject({ _rev: 1 })
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})

it('删除计时收到无关的时长校验错误时原样保留命令', async () => {
  const id = 'removed'
  await db.sessions.put({ id, _rev: 3 })
  await enqueueDelete('sessions', id)
  syncApi.commands.mockRejectedValueOnce({ code: 42201, data: { record_id: id } })
  expect(await syncNow()).toBe(false)
  expect(syncState.pendingConflicts).toEqual([])
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
  expect(await db.outbox.count()).toBe(0)
})

it.each(['conflict', 'invalid'])('异常%s响应不能将正文缺失当成云端已删除', async (kind) => {
  const invalid = kind === 'invalid'
  const table = invalid ? 'sessions' : 'tasks'
  const local = { id: 't', title: '本机编辑', actualSec: 360, _rev: 2 }
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord(table, local, { create: true })
  if (invalid) {
    syncApi.commands.mockRejectedValueOnce({
      code: 42201,
      data: { record_id: 't' },
      message: '无效计时',
    })
    syncApi.records.mockResolvedValueOnce({ cursor: 5 })
  } else {
    syncApi.commands.mockRejectedValueOnce({
      code: 40902,
      data: { conflicts: [{ id: 't', revision: 3 }] },
    })
  }
  const outcome = await syncNow()
  await waitForSync()
  expect(outcome).toBe(false)
  expect(await db[table].get('t')).toEqual(local)
  expect(await db.outbox.count()).toBe(1)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeDefined()
  expect(await db.syncMeta.get('conflict:t')).toBeUndefined()
  expect(syncState.pendingConflicts).toEqual([])
})

it.each(['pull', 'ack', 'conflict'])(
  '云端删除与本机草稿同名的任务时只删学习数据（%s）',
  async (kind) => {
    const id = 'ai:draft'
    const draft = { key: id, value: { text: '还没发送的私有文字' }, version: 'draft-1' }
    await db.kv.put(draft)
    await db.tasks.put({ id, title: '和草稿同名', _rev: 1 })
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    if (kind === 'pull') {
      syncApi.records.mockResolvedValueOnce({
        records: [{ id, revision: 2, record: null }],
        cursor: 33,
      })
    } else {
      await enqueueDelete('tasks', id)
      if (kind === 'conflict')
        syncApi.commands.mockRejectedValueOnce({
          code: 40902,
          data: { conflicts: [{ id, revision: 2, record: null }] },
        })
    }
    expect(await syncNow()).toBe(true)
    if (kind === 'conflict') await resolveConflict(id, 'cloud')
    expect(await db.tasks.get(id)).toBeUndefined()
    expect(await db.kv.get(id)).toEqual(draft)
  },
)

it.each(['preferences', 'profile'])('拒绝将 %s 写入本机草稿键', async (type) => {
  const id = type === 'profile' ? 'profile' : 'learning-settings'
  const draft = { key: 'ai:draft', value: { text: '保留草稿' } }
  await db.kv.put(draft)
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  syncApi.records.mockResolvedValueOnce({
    records: [{ id, revision: 2, record: { id, type, key: draft.key, value: {} } }],
    cursor: 9,
  })
  expect(await syncNow()).toBe(false)
  expect(await db.kv.get(draft.key)).toEqual(draft)
  expect(await db.syncMeta.get('pullCursor')).toBeUndefined()
})

it('有效分页仍可自动继续，云端设置允许写入和删除', async () => {
  const id = 'profile'
  await db.syncMeta.bulkPut([
    { key: 'bootstrapDone', value: 1 },
    { key: 'pullCursor', value: 2 },
  ])
  syncApi.records
    .mockResolvedValueOnce({
      records: [
        {
          id,
          revision: 2,
          record: { id, type: 'profile', key: id, value: { nickname: '本地验收' } },
        },
      ],
      cursor: 3,
      hasMore: true,
    })
    .mockResolvedValueOnce({ records: [pulledTask('a', 1)], cursor: 4, hasMore: false })
  expect(await syncNow()).toBe(true)
  await waitForSync()
  expect(syncApi.records).toHaveBeenLastCalledWith({ since: 3 })
  expect((await db.tasks.get('a'))._rev).toBe(1)
  expect((await db.kv.get(id)).value.nickname).toBe('本地验收')
  syncApi.records.mockResolvedValueOnce({ records: [{ id, revision: 3, record: null }], cursor: 5 })
  expect(await syncNow()).toBe(true)
  expect(await db.kv.get(id)).toBeUndefined()
  expect((await db.syncMeta.get('pullCursor')).value).toBe(5)
})

it.each(['local', 'cloud'])(
  '另一窗口已选择 %s，旧窗口同步时须采纳裁决并继续收发新版本',
  async (choice) => {
    const second = await import('../src/sync/engine.js?second-window')
    const id = 't'
    const cloud = pulledTask(id, 2)
    try {
      await writeRecord('tasks', { id, title: '待确认的本机内容' }, { create: true })
      syncApi.commands.mockRejectedValueOnce({ code: 40902, data: { conflicts: [cloud] } })
      expect(await syncNow()).toBe(true)
      expect(syncState.pendingConflicts).toHaveLength(1)
      await second.initSyncForUser()
      expect(second.syncState.pendingConflicts).toHaveLength(1)
      await second.resolveConflict(id, choice)
      expect(await db.syncMeta.get('conflict:t')).toBeUndefined()
      const next = { id, revision: 4, record: { id, type: 'task', title: '其他设备的后续编辑' } }
      syncApi.records.mockResolvedValueOnce({ records: [next], cursor: 20 })
      expect(await syncNow()).toBe(true)
      expect((await db.syncMeta.get('pullCursor')).value).toBe(20)
      if (choice === 'local') {
        expect(syncApi.commands.mock.calls.at(-1)[1]).toMatchObject([
          { id, expectedRevision: 2, record: { title: '待确认的本机内容' } },
        ])
      }
      expect(await db.outbox.count()).toBe(0)
      expect(await db.tasks.get(id)).toMatchObject({ title: next.record.title, _rev: 4 })
      expect(syncState.pendingConflicts).toHaveLength(0)
    } finally {
      second.resetSyncRuntime()
    }
  },
)

it('打开页面后别处才挂起的冲突也会显示，离线时不会漏掉提示', async () => {
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  const conflict = {
    id: 't',
    type: 'task',
    localRecord: { id: 't', title: '待处理' },
    serverRecord: pulledTask('t', 2).record,
    serverRevision: 2,
  }
  await db.syncMeta.put({ key: 'conflict:t', value: conflict })
  syncApi.records.mockRejectedValueOnce(new Error('offline'))
  expect(await syncNow()).toBe(false)
  expect(syncState.pendingConflicts).toEqual([conflict])
  await db.syncMeta.delete('conflict:t')
  expect(await syncNow()).toBe(true)
  expect(syncState.pendingConflicts).toEqual([])
})

it('拉取在途时其他窗口完成冲突裁决，不能跳过新记录后推进游标', async () => {
  const id = 't'
  await writeRecord('tasks', { id, title: '本机稿' }, { create: true })
  syncApi.commands.mockRejectedValueOnce({ code: 40902, data: { conflicts: [pulledTask(id, 2)] } })
  expect(await syncNow()).toBe(true)
  expect(syncState.pendingConflicts).toHaveLength(1)
  await db.syncMeta.delete('pullCursor')
  syncApi.records.mockImplementationOnce(async () => {
    await db.transaction('rw', db.syncMeta, db.tasks, async () => {
      await db.syncMeta.delete('conflict:t')
      await db.tasks.put({ id, title: '刚选择的旧云端版', _rev: 2 })
    })
    return { cursor: 5, records: [pulledTask(id, 3)] }
  })
  expect(await syncNow()).toBe(true)
  expect((await db.syncMeta.get('pullCursor')).value).toBe(5)
  expect((await db.tasks.get(id))._rev).toBe(3)
  expect(syncState.pendingConflicts).toEqual([])
})

it('两个新窗口一起首登，预置记录只入队一次，共用同一批次', async () => {
  const second = await import('../src/sync/engine.js?second-window')
  const local = [
    { id: 'math', name: '数学' },
    { id: 'english', name: '英语' },
  ]
  await db.subjects.bulkAdd(local)
  const barrier = Promise.withResolvers()
  let pulls = 0
  const firstPull = async () => {
    if (++pulls === 2) barrier.resolve()
    await barrier.promise
    return { records: [], cursor: 0 }
  }
  syncApi.records.mockImplementationOnce(firstPull).mockImplementationOnce(firstPull)
  const commands = []
  syncApi.commands.mockImplementation(async (operationId, changes) => {
    commands.push({ operationId, changes })
    throw new Error('保留批次供下次重放')
  })
  try {
    await Promise.all([syncNow(), second.syncNow()])
    const outbox = await db.outbox.toArray()
    expect(outbox.map((row) => row.recordId).sort()).toEqual(['english', 'math'])
    expect(outbox.every((row) => row.version)).toBe(true)
    expect(commands).toHaveLength(2)
    expect(commands[0].changes).toHaveLength(2)
    expect(commands[1]).toEqual(commands[0])
  } finally {
    second.resetSyncRuntime()
  }
})

it('首登入队中断，不能只留下半份队列或标记已完成', async () => {
  await db.tasks.bulkPut([
    { id: 'a', title: '任务A' },
    { id: 'b', title: '任务B' },
  ])
  const failSecond = (_key, row) => {
    if (row.recordId === 'b') throw new Error('写入中断')
  }
  db.outbox.hook('creating', failSecond)
  try {
    expect(await syncNow()).toBe(false)
  } finally {
    db.outbox.hook('creating').unsubscribe(failSecond)
  }
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('bootstrapDone')).toBeUndefined()
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[0][1].map((row) => row.id)).toEqual(['a', 'b'])
  expect(await db.outbox.count()).toBe(0)
})

it('其他窗口已挂起冲突但本页尚未初始化，首登也不能重发该任务', async () => {
  const id = 'unresolved'
  const local = { id, title: '保留待裁决内容' }
  await db.tasks.add(local)
  const held = {
    id,
    type: 'task',
    localRecord: { ...local, type: 'task' },
    serverRecord: pulledTask(id, 3).record,
    serverRevision: 3,
  }
  await db.syncMeta.put({ key: 'conflict:' + id, value: held })
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.outbox.count()).toBe(0)
  expect(await db.tasks.get(id)).toEqual(local)
  expect(syncState.pendingConflicts).toEqual([held])
})

async function seedLegacyCopies(mode) {
  const id = 'old-first-login'
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.add({ id, title: '本机原任务' })
  const copy = {
    recordId: id,
    type: 'task',
    record: { id, type: 'task', title: '本机原任务' },
    expectedRevision: 0,
    opId: '',
    createdAt: 1,
  }
  await db.outbox.bulkAdd([copy, { ...copy, createdAt: 2 }])
  const items = await db.outbox.toArray()
  if (mode !== 'unsent') {
    await db.syncMeta.put({
      key: 'pendingLearningCommand',
      value: {
        operationId: 'old-command',
        items: mode === 'single' ? [items[0]] : items,
      },
    })
  }
  syncApi.commands.mockImplementation(async (operationId, changes) => {
    if (new Set(changes.map((c) => c.id)).size !== changes.length)
      throw { status: 400, code: 40004 }
    return { operationId, ...ack(changes) }
  })
  return { id, items }
}

it.each(['unsent', 'duplicate', 'single'])(
  '升级后旧首登副本 %s 只发一次且不会挡住后续任务',
  async (mode) => {
    const { id } = await seedLegacyCopies(mode)
    await writeRecord('tasks', { id: 'after-copy', title: '后续任务' }, { create: true })
    expect(await syncNow()).toBe(true)
    await syncNow()
    const calls = syncApi.commands.mock.calls
    expect(calls.flatMap(([, changes]) => changes.map((c) => c.id))).toEqual([id, 'after-copy'])
    if (mode === 'single') expect(calls[0][0]).toBe('old-command')
    else expect(calls[0][0]).not.toBe('old-command')
    expect((await db.tasks.get(id))._rev).toBe(1)
    expect((await db.tasks.get('after-copy'))._rev).toBe(1)
    expect(await db.outbox.count()).toBe(0)
    expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  },
)

it.each(['edited', 'deleted'])(
  '旧批次的重复记录已被本机%s时保留最新操作，丢响应后重放修复后的命令',
  async (mode) => {
    const { id } = await seedLegacyCopies('duplicate')
    if (mode === 'edited') await patchRecord('tasks', id, { title: '离线再编辑' })
    else await enqueueDelete('tasks', id)
    syncApi.commands.mockRejectedValueOnce(new Error('响应丢失'))
    expect(await syncNow()).toBe(false)
    const first = syncApi.commands.mock.calls[0]
    expect(first[0]).not.toBe('old-command')
    expect(first[1]).toHaveLength(1)
    if (mode === 'edited') expect(first[1][0].record.title).toBe('离线再编辑')
    else expect(first[1][0].record).toBeNull()
    db.close()
    await db.open()
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[1]).toEqual(first)
    expect(await db.outbox.count()).toBe(0)
    if (mode === 'edited')
      expect(await db.tasks.get(id)).toMatchObject({ title: '离线再编辑', _rev: 1 })
    else expect(await db.tasks.get(id)).toBeUndefined()
  },
)

it.each([
  ['type', { type: 'subject' }],
  ['id', { record: { id: 'other', type: 'task', title: '另一条' } }],
  ['missing', { record: undefined }],
  ['unknown', { type: 'future', record: { id: 'bad', type: 'future' } }],
  ['revision', { expectedRevision: -1 }],
  ...['user_id', 'userId', 'owner', 'apiKey', 'password', 'token', 'revision'].map((key) => [
    'body-' + key,
    { record: { type: 'task', id: 'bad', title: '保留原件', [key]: null } },
  ]),
  [
    'setting-key',
    {
      type: 'profile',
      recordId: 'profile',
      record: { type: 'profile', id: 'profile', key: 'ai:draft', value: {} },
    },
  ],
  ['reserved', { type: 'subject', recordId: 'learning-settings', record: null }],
])('未发送的 %s 异常项保留原件，不拖住其他上传和拉取', async (_, patch) => {
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.outbox.add({
    recordId: 'bad',
    type: 'task',
    expectedRevision: 0,
    createdAt: 1,
    record: { type: 'task', id: 'bad', title: '保留原件' },
    ...patch,
  })
  const original = await db.outbox.toArray()
  await writeRecord('tasks', { id: 'good', title: '正常任务' })
  syncApi.records.mockResolvedValue({ records: [pulledTask('cloud', 2)], cursor: 2 })
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands.mock.calls[0][1].map((row) => row.id)).toEqual(['good'])
  expect(await db.tasks.get('good')).toMatchObject({ _rev: 1 })
  expect(await db.tasks.get('cloud')).toMatchObject({ _rev: 2 })
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  db.close()
  await db.open()
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect(await db.outbox.toArray()).toEqual(original)
})

it.each(['before', 'during'])('删除命令 %s 遇到其他表的同编号内容时保留原文', async (when) => {
  const id = 'same-key'
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.put({ id, title: '旧任务', _rev: 4 })
  await enqueueDelete('tasks', id)
  const original = await db.outbox.toArray()
  const subject = { id, name: '不能被任务删除的科目' }
  if (when === 'before') await db.subjects.add(subject)
  else
    syncApi.commands.mockImplementationOnce(async (_, changes) => {
      await db.subjects.add(subject)
      return ack(changes)
    })
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(when === 'before' ? 0 : 1)
  expect(await db.subjects.get(id)).toEqual(subject)
  expect(await db.outbox.toArray()).toEqual(original)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})

it.each(['local', 'cloud'])('冲突挂起后另一表出现同编号记录时拒绝旧裁决 %s', async (choice) => {
  const id = 'held-key'
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.put({ id, title: '旧任务', _rev: 1 })
  await enqueueDelete('tasks', id)
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id, revision: 2, record: null }] },
  })
  await syncNow()
  const held = await db.syncMeta.get('conflict:' + id)
  expect(held.value.type).toBe('task')
  const subject = { id, name: '另一窗口的科目' }
  await db.subjects.put(subject)
  expect(await resolveConflict(id, choice)).toBe('copies')
  expect(await db.syncMeta.get('conflict:' + id)).toEqual(held)
  expect(await db.subjects.get(id)).toEqual(subject)
  expect(await db.outbox.count()).toBe(0)
})

it.each(['ack', 'conflict'])(
  '回执 %s 到达前队列正文被替换为其他类型时不丢弃原件',
  async (result) => {
    const id = 'late'
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    await writeRecord('tasks', { id, title: '原本发出的任务' })
    const [original] = await db.outbox.toArray()
    const changed = { ...original, record: { id, type: 'subject', name: '待核对的科目' } }
    syncApi.commands.mockImplementationOnce(async (_, changes) => {
      await db.tasks.delete(id)
      await db.outbox.put(changed)
      if (result === 'conflict') throw { code: 40902, data: { conflicts: [pulledTask(id, 2)] } }
      return ack(changes)
    })
    expect(await syncNow()).toBe(false)
    expect(await db.tasks.get(id)).toBeUndefined()
    expect(await db.outbox.toArray()).toEqual([changed])
    expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
    expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  },
)

it('异常项不改变其他已发命令的重放编号和原文', async () => {
  const { items } = await seedLegacyCopies('single')
  await db.outbox.add({
    recordId: 'bad',
    type: 'timeNode',
    record: { id: 'bad', type: 'task', title: '保留' },
    createdAt: 3,
    expectedRevision: 0,
  })
  await syncNow()
  expect(syncApi.commands.mock.calls[0]).toEqual([
    'old-command',
    [{ id: items[0].recordId, record: items[0].record, expectedRevision: 0 }],
  ])
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect(await db.outbox.toArray()).toMatchObject([{ recordId: 'bad' }])
})

it('内容不一致的无版本记录不自动丢弃', async () => {
  const { items } = await seedLegacyCopies('unsent')
  await db.outbox.update(items[1].id, { record: { ...items[1].record, title: '另一份未确认内容' } })
  const before = await db.outbox.toArray()
  expect(await syncNow()).toBe(false)
  expect(await db.outbox.toArray()).toEqual(before)
})

it('替换旧批次时写入中断，保留两个原始副本及原始命令', async () => {
  const { items } = await seedLegacyCopies('duplicate')
  const fail = () => {
    throw new Error('保存失败')
  }
  db.syncMeta.hook('updating', fail)
  try {
    expect(await syncNow()).toBe(false)
  } finally {
    db.syncMeta.hook('updating').unsubscribe(fail)
  }
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toEqual(items)
  expect((await db.syncMeta.get('pendingLearningCommand')).value).toEqual({
    operationId: 'old-command',
    items,
  })
  expect(await syncNow()).toBe(true)
  expect(await db.outbox.count()).toBe(0)
})

it('有效的单条旧命令已在途并发生编辑时，先原样重放，再发送新版', async () => {
  const { id, items } = await seedLegacyCopies('single')
  await patchRecord('tasks', id, { title: '命令在途时的新内容' })
  expect(await syncNow()).toBe(true)
  await waitForSync()
  expect(syncApi.commands.mock.calls[0]).toEqual([
    'old-command',
    [{ id, expectedRevision: 0, record: items[0].record }],
  ])
  expect(syncApi.commands.mock.calls[1][1]).toMatchObject([
    { id, expectedRevision: 1, record: { title: '命令在途时的新内容' } },
  ])
  expect(await db.tasks.get(id)).toMatchObject({ title: '命令在途时的新内容', _rev: 2 })
  expect(await db.outbox.count()).toBe(0)
})

it('同名同内容但有独立编辑版本的记录不当成旧首登副本', async () => {
  const { items } = await seedLegacyCopies('unsent')
  await db.outbox.update(items[1].id, { version: 'independent-edit' })
  const before = await db.outbox.toArray()
  expect(await syncNow()).toBe(false)
  expect(await db.outbox.toArray()).toEqual(before)
})

async function divergentCopies(mode = 'unsent') {
  const { id, items } = await seedLegacyCopies(mode)
  items[1].record.title = '另一窗口的任务'
  await db.outbox.put(items[1])
  if (mode === 'duplicate') {
    await db.syncMeta.put({
      key: 'pendingLearningCommand',
      value: { operationId: 'old-command', items },
    })
  }
  return { id, items }
}

it.each(['unsent', 'duplicate'])(
  '分歧副本 %s 保留原文，不影响后续上传、云端拉取及断网重试',
  async (mode) => {
    const { id, items } = await divergentCopies(mode)
    await writeRecord('tasks', { id: 'next', title: '另一项' })
    syncApi.records.mockResolvedValue({
      records: [pulledTask(id, 2), pulledTask('remote', 3)],
      cursor: 3,
    })
    syncApi.commands.mockRejectedValueOnce(new Error('响应丢失'))
    expect(await syncNow()).toBe(false)
    const command = syncApi.commands.mock.calls[0]
    expect(command[0]).not.toBe('old-command')
    expect(command[1].map((change) => change.id)).toEqual(['next'])
    db.close()
    await db.open()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands.mock.calls[1]).toEqual(command)
    expect(await db.tasks.get('next')).toMatchObject({ _rev: 1 })
    expect(await db.tasks.get('remote')).toMatchObject({ _rev: 3 })
    expect(await db.tasks.get(id)).toEqual({ id, title: '本机原任务' })
    expect(await db.outbox.toArray()).toEqual(items)
    expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).toHaveBeenCalledTimes(2)
  },
)

it('分歧副本跨越 200 条批次边界，不能先发其中一份', async () => {
  const { items } = await divergentCopies()
  items[1].createdAt = 300
  await db.outbox.put(items[1])
  const next = Array.from({ length: 200 }, (_, i) => ({
    recordId: 'later-' + i,
    type: 'task',
    createdAt: 2 + i,
    expectedRevision: 0,
    record: { type: 'task', id: 'later-' + i, title: '后续任务' },
    version: 'v1',
  }))
  await db.outbox.bulkAdd(next)
  await syncNow()
  expect(syncApi.commands.mock.calls[0][1].map((row) => row.id)).toEqual(
    next.map((row) => row.recordId),
  )
  expect(await db.outbox.toArray()).toEqual(items)
})

it.each(['ack', 'conflict'])('单条旧命令重放收到 %s，不能覆盖或丢弃分歧副本', async (result) => {
  const { id, items } = await divergentCopies('single')
  if (result === 'conflict') {
    syncApi.commands.mockRejectedValueOnce({
      code: 40902,
      data: { conflicts: [pulledTask(id, 2)] },
    })
  }
  await syncNow()
  expect(syncApi.commands.mock.calls[0]).toEqual([
    'old-command',
    [{ id, expectedRevision: 0, record: items[0].record }],
  ])
  expect(await db.outbox.toArray()).toEqual(items)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
  expect(await db.tasks.get(id)).toEqual({ id, title: '本机原任务' })
  await syncNow()
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
})

it('删除未同步任务不能让旧副本单独出队复活', async () => {
  const { id, items } = await divergentCopies()
  await enqueueDelete('tasks', id)
  await syncNow()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.tasks.get(id)).toBeUndefined()
  expect(await db.outbox.toArray()).toMatchObject([{ record: null }, items[1]])
})

it('仅剩无效分歧批次时清理命令，保留副本并继续拉取', async () => {
  const { items } = await divergentCopies('duplicate')
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(syncApi.records).toHaveBeenCalled()
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(await db.outbox.toArray()).toEqual(items)
})

it.each(['original', 'alternate', 'deleted'])(
  '选择本机版本 %s 后只发选定的任务或删除',
  async (choice) => {
    const { id, items } = await divergentCopies()
    if (choice === 'deleted') await enqueueDelete('tasks', id)
    const [group] = await inspectLocalCopies(db)
    const selected = group.rows[choice === 'alternate' ? 1 : 0]
    expect(await resolveLocalCopy(localAccountScope(), group, selected.id)).toBe(true)
    expect(await inspectLocalCopies(db)).toEqual([])
    const saved = await db.outbox.toArray()
    expect(saved).toHaveLength(1)
    expect(saved[0].version).toBeTruthy()
    expect(saved[0].record).toEqual(selected.record)
    if (choice === 'deleted') expect(await db.tasks.get(id)).toBeUndefined()
    else
      expect((await db.tasks.get(id)).title).toBe(
        items[choice === 'alternate' ? 1 : 0].record.title,
      )
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, record: selected.record, expectedRevision: 0 },
    ])
    expect(await db.outbox.count()).toBe(0)
  },
)

async function offlineVersions(type) {
  const id = 'offline-' + type
  const table = type === 'subject' ? 'subjects' : 'timeNodes'
  const records =
    type === 'subject'
      ? [
          { id, name: '数学', archived: 0 },
          { id, name: '高数', archived: 1 },
        ]
      : ['2028-02-29', '2028-03-01'].map((target_date) => ({
          id,
          value: { node_name: '初试', target_date, show_on_home: false },
        }))
  await db[table].put({ ...records[0], _rev: 0 })
  await db.outbox.bulkAdd(
    records.map((record, i) => ({
      type,
      recordId: id,
      expectedRevision: 0,
      record: { ...record, type },
      version: 'copy-' + i,
      opId: '',
      createdAt: i,
    })),
  )
  return { id, table, records, items: await db.outbox.toArray() }
}

it.each(['subject', 'timeNode'])('%s 选择后重开只同步所选版本，回执更新原表', async (type) => {
  const { id, table, records, items } = await offlineVersions(type)
  const [group] = await inspectLocalCopies(db)
  expect(group).toMatchObject({ type, current: items[0].id })
  expect(await resolveLocalCopy(localAccountScope(), group, items[1].id)).toBe(true)
  resetSyncRuntime()
  db.close()
  await db.open()
  expect(await db[table].get(id)).toEqual(records[1])
  expect(await db.tasks.get(id)).toBeUndefined()
  const saved = await db.outbox.toArray()
  expect(saved).toMatchObject([
    { recordId: id, type, expectedRevision: 0, record: items[1].record },
  ])
  expect(items.map((row) => row.version)).not.toContain(saved[0].version)
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[0][1]).toEqual([
    { id, record: items[1].record, expectedRevision: 0 },
  ])
  expect(await db[table].get(id)).toEqual({ ...records[1], _rev: 1 })
  expect(await db.outbox.count()).toBe(0)
})

it.each([0, 1])('已删除的时间节点允许明确保持删除或恢复另一份 %i', async (choice) => {
  const { id, items, records } = await offlineVersions('timeNode')
  await enqueueDelete('timeNodes', id)
  const [group] = await inspectLocalCopies(db)
  expect(group.current).toBe(items[0].id)
  expect(await resolveLocalCopy(localAccountScope(), group, items[choice].id)).toBe(true)
  expect(await db.timeNodes.get(id)).toEqual(choice ? records[1] : undefined)
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[0][1]).toEqual([
    { id, expectedRevision: 0, record: choice ? items[1].record : null },
  ])
})

it.each([
  ['subject', 'delete'],
  ['subject', 'blank'],
  ['subject', 'other-table'],
  ['subject', 'conflict'],
  ['subject', 'revision'],
  ['subject', 'live'],
  ['timeNode', 'invalid-date'],
  ['timeNode', 'replay'],
  ['timeNode', 'wrong-type'],
  ['timeNode', 'local-revision'],
  ['timeNode', 'other-table'],
])('%s 核对期间出现 %s，保留全部副本且拒绝旧选择', async (type, change) => {
  const { id, table, items } = await offlineVersions(type)
  const [snapshot] = await inspectLocalCopies(db)
  const other = items[1]
  if (change === 'delete') await enqueueDelete(table, id)
  if (change === 'blank') await db.outbox.update(other.id, { 'record.name': '  ' })
  if (change === 'other-table') await db.mistakes.put({ id, content: '同名错题' })
  if (change === 'conflict') await db.syncMeta.put({ key: 'conflict:' + id, value: { id } })
  if (change === 'revision') await db.outbox.update(other.id, { expectedRevision: 3 })
  if (change === 'live') await db[table].update(id, { name: '本机未入队的修改' })
  if (change === 'invalid-date')
    await db.outbox.update(other.id, { 'record.value.target_date': '2027-02-29' })
  if (change === 'replay')
    await db.syncMeta.put({
      key: 'pendingLearningCommand',
      value: { operationId: 'old', items: [other] },
    })
  if (change === 'wrong-type') await db.outbox.update(other.id, { 'record.type': 'subject' })
  if (change === 'local-revision') await db[table].update(id, { _rev: 1 })
  const read = async () => [
    await db[table].get(id),
    await db.outbox.toArray(),
    await db.syncMeta.toArray(),
  ]
  const before = await read()
  expect(before[1]).toHaveLength(2)
  expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
  expect(await resolveLocalCopy(localAccountScope(), snapshot, other.id)).toBe(false)
  expect(await read()).toEqual(before)
})

it.each(['edit', 'live', 'replay', 'conflict', 'another-tab'])(
  '核对期间发生 %s 后旧选择不能覆盖新状态',
  async (action) => {
    const { id, items } = await divergentCopies()
    const [group] = await inspectLocalCopies(db)
    if (action === 'edit') await patchRecord('tasks', id, { title: '新改动' })
    if (action === 'live') await db.tasks.update(id, { title: '仅本地改动' })
    if (action === 'replay')
      await db.syncMeta.put({
        key: 'pendingLearningCommand',
        value: { operationId: 'old', items: [items[0]] },
      })
    if (action === 'conflict') await db.syncMeta.put({ key: 'conflict:' + id, value: { id } })
    if (action === 'another-tab') await resolveLocalCopy(localAccountScope(), group, items[0].id)
    const before = [
      await db.outbox.toArray(),
      await db.tasks.toArray(),
      await db.syncMeta.toArray(),
    ]
    expect(await resolveLocalCopy(localAccountScope(), group, items[1].id)).toBe(false)
    expect([
      await db.outbox.toArray(),
      await db.tasks.toArray(),
      await db.syncMeta.toArray(),
    ]).toEqual(before)
  },
)

it('本机版本裁决遇到写入中断时，副本和任务全部回滚', async () => {
  const { id, items } = await divergentCopies()
  const [group] = await inspectLocalCopies(db)
  const fail = () => {
    throw new Error('本机队列写入失败')
  }
  db.outbox.hook('creating', fail)
  try {
    await expect(resolveLocalCopy(localAccountScope(), group, items[1].id)).rejects.toThrow(
      '写入失败',
    )
  } finally {
    db.outbox.hook('creating').unsubscribe(fail)
  }
  expect(await db.outbox.toArray()).toEqual(items)
  expect(await db.tasks.get(id)).toEqual({ id, title: '本机原任务' })
})

it('未确认的云端版本仍按原流程裁决，不把本机选择当作允许覆盖云端', async () => {
  const { id, items } = await divergentCopies('single')
  const [locked] = await inspectLocalCopies(db)
  expect(locked.rows).toBeUndefined()
  await syncNow()
  const [group] = await inspectLocalCopies(db)
  await resolveLocalCopy(localAccountScope(), group, items[1].id)
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id, revision: 1, record: items[0].record }] },
  })
  await syncNow()
  expect(syncState.pendingConflicts).toMatchObject([
    {
      id,
      serverRecord: items[0].record,
      localRecord: items[1].record,
      serverRevision: 1,
    },
  ])
})

it.each(['edit', 'delete', 'restore'])('本机是第二份时 %s 不覆盖第一份', async (mode) => {
  const { id, items } = await divergentCopies()
  await db.tasks.put({ id, title: items[1].record.title })
  if (mode === 'edit') await patchRecord('tasks', id, { title: '修改后的任务' })
  if (mode === 'restore') await writeRecord('tasks', { id, title: '修改后的任务' })
  if (mode === 'delete') await enqueueDelete('tasks', id)
  const rows = await db.outbox.toArray()
  expect(rows).toHaveLength(2)
  expect(rows[0]).toEqual(items[0])
  expect(rows[1].record).toEqual(
    mode === 'delete' ? null : { id, title: '修改后的任务', type: 'task' },
  )
  expect((await inspectLocalCopies(db))[0].current).toBe(items[1].id)
})

it('直接编辑未发出的相同旧副本无需重复选择', async () => {
  const { id } = await seedLegacyCopies('unsent')
  await patchRecord('tasks', id, { title: '最新任务' })
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[0][1]).toEqual([
    { id, expectedRevision: 0, record: { id, title: '最新任务', type: 'task' } },
  ])
  expect(await db.outbox.count()).toBe(0)
})

it('请求发出后其他窗口才追加的副本也不能被回执覆盖', async () => {
  const id = 'late-copy'
  await writeRecord('tasks', { id, title: '原任务' })
  syncApi.commands.mockImplementationOnce(async (_key, changes) => {
    const { id: key, ...first } = await db.outbox.toCollection().first()
    await db.outbox.add({ ...first, version: 'late', record: { ...first.record, title: '另一份' } })
    return ack(changes)
  })
  expect(await syncNow()).toBe(false)
  expect(await db.tasks.get(id)).toEqual({ id, title: '原任务' })
  expect((await inspectLocalCopies(db))[0].rows).toHaveLength(2)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})

it('其他类型的分歧内容只隔离，不作为任务裁决', async () => {
  const { id, items } = await divergentCopies()
  await db.outbox.update(items[1].id, {
    type: 'session',
    record: { id, type: 'session', actualSec: 900 },
  })
  const before = await db.outbox.toArray()
  await writeRecord('tasks', { id: 'normal', title: '独立任务' })
  expect(await syncNow()).toBe(false)
  expect((await db.tasks.get('normal'))._rev).toBe(1)
  const [group] = await inspectLocalCopies(db)
  expect(group.rows).toBeUndefined()
  expect(await resolveLocalCopy(localAccountScope(), group, items[0].id)).toBe(false)
  expect(await db.outbox.toArray()).toEqual(before)
})

it('裁决写入期间会话失效，事务回滚两份本机记录', async () => {
  const { id, items } = await divergentCopies()
  const [group] = await inspectLocalCopies(db)
  let active = true
  const scope = {
    ...localAccountScope(),
    assertCurrent() {
      if (!active) throw new Error('会话已失效')
    },
  }
  const expire = () => {
    active = false
  }
  db.outbox.hook('creating', expire)
  try {
    await expect(resolveLocalCopy(scope, group, items[1].id)).rejects.toThrow('会话已失效')
  } finally {
    db.outbox.hook('creating').unsubscribe(expire)
  }
  expect(await db.outbox.toArray()).toEqual(items)
  expect(await db.tasks.get(id)).toEqual({ id, title: '本机原任务' })
})

it.each(['subject', 'mistake'])(
  '重开后保留 %s 的非当前副本，修改和删除只涉及当前项',
  async (type) => {
    const table = type + 's',
      id = 'divergent-' + type
    const field = type === 'subject' ? 'name' : 'content'
    const row = (value) => ({ id, [field]: value })
    await db[table].put(row('B'))
    await db.outbox.bulkAdd(
      ['A', 'B'].map((name, i) => ({
        recordId: id,
        type,
        expectedRevision: 0,
        record: { ...row(name), type },
        opId: '',
        createdAt: i + 1,
      })),
    )
    if (type === 'subject') {
      const { useSubjectsStore } = await import('../src/stores/subjects')
      await useSubjectsStore().update(id, { name: 'C' })
    } else {
      const { useMistakesStore } = await import('../src/stores/mistakes')
      await useMistakesStore().update(id, { content: 'C' })
    }
    db.close()
    await db.open()
    const values = async () => (await db.outbox.toArray()).map((r) => r.record?.[field] ?? null)
    expect(await values()).toEqual(['A', 'C'])
    await enqueueDelete(table, id)
    expect(await values()).toEqual(['A', null])
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).not.toHaveBeenCalled()
  },
)

it('找不到编辑前的科目副本时另存新版本，保留原两项', async () => {
  const id = 'invisible'
  await db.subjects.put({ id, name: 'local' })
  await db.outbox.bulkAdd(
    ['A', 'B'].map((name) => ({
      recordId: id,
      type: 'subject',
      expectedRevision: 0,
      record: { id, name, type: 'subject' },
      opId: '',
    })),
  )
  await writeRecord('subjects', { id, name: 'C' })
  expect((await db.outbox.toArray()).map((r) => r.record.name)).toEqual(['A', 'B', 'C'])
})

it.each(['before', 'receipt', 'conflict'])(
  '同编号的科目和任务都在本机时保留两份正文及排队版本（%s）',
  async (when) => {
    const id = 'shared-id'
    const subject = { id, name: '原有科目', _rev: 2 }
    const task = { id, title: '离线任务' }
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    await writeRecord('tasks', task)
    const pending = await db.outbox.toArray()
    if (when === 'before') await db.subjects.put(subject)
    else
      syncApi.commands.mockImplementationOnce(async (_, changes) => {
        await db.subjects.put(subject)
        if (when === 'conflict')
          throw { code: 40902, data: { conflicts: [{ id, revision: 3, record: null }] } }
        return ack(changes)
      })
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).toHaveBeenCalledTimes(when === 'before' ? 0 : 1)
    db.close()
    await db.open()
    await writeRecord('tasks', { id: 'other', title: '正常任务' })
    syncApi.records.mockResolvedValue({ records: [pulledTask('pulled', 3)], cursor: 3 })
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands.mock.calls.at(-1)[1].map((item) => item.id)).toEqual(['other'])
    expect((await db.tasks.get('pulled'))._rev).toBe(3)
    expect(await db.tasks.get(id)).toEqual(task)
    expect(await db.subjects.get(id)).toEqual(subject)
    expect(await db.outbox.toArray()).toEqual(pending)
    expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  },
)

it.each(['local', 'cloud'])(
  '云端科目与本机任务同编号，重开后的 %s 选择不能混用两种类型',
  async (choice) => {
    const id = 'cross-type'
    const local = { id, title: '本机任务' }
    const remote = { id, type: 'subject', name: '云端科目' }
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    await writeRecord('tasks', local)
    syncApi.commands.mockRejectedValueOnce({
      code: 40902,
      data: { conflicts: [{ id, revision: 4, record: remote }] },
    })
    await syncNow()
    const held = await db.syncMeta.get('conflict:' + id)
    expect(held.value.serverRecord).toEqual(remote)
    resetSyncRuntime()
    db.close()
    await db.open()
    await syncNow()
    expect(await resolveConflict(id, choice)).toBe('copies')
    expect(await db.tasks.get(id)).toEqual(local)
    expect(await db.subjects.get(id)).toBeUndefined()
    expect(await db.outbox.count()).toBe(0)
    expect(await db.syncMeta.get('conflict:' + id)).toEqual(held)
  },
)

it('未指明类型的云端删除不能同时删除同编号的科目与任务，重开仍可核对', async () => {
  const id = 'ambiguous-delete'
  const subject = { id, name: '高数', _rev: 1 }
  const task = { id, title: '整理错题', _rev: 2 }
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.tasks.put(task)
  await db.subjects.put(subject)
  syncApi.records.mockResolvedValueOnce({
    records: [{ id, record: null, revision: 3 }, pulledTask('normal', 4)],
    cursor: 9,
  })
  await syncNow()
  expect(await db.tasks.get(id)).toEqual(task)
  expect(await db.subjects.get(id)).toEqual(subject)
  expect((await db.tasks.get('normal'))._rev).toBe(4)
  expect((await db.syncMeta.get('pullCursor')).value).toBe(9)
  const held = await db.syncMeta.get('conflict:' + id)
  expect(held.value).toMatchObject({
    id,
    serverRecord: null,
    serverRevision: 3,
    ambiguousTypes: true,
  })
  resetSyncRuntime()
  db.close()
  await db.open()
  await syncNow()
  expect(await resolveConflict(id, 'cloud')).toBe('copies')
  expect(await resolveConflict(id, 'local')).toBe('copies')
  expect(await db.tasks.get(id)).toEqual(task)
  expect(await db.subjects.get(id)).toEqual(subject)
  expect(await db.syncMeta.get('conflict:' + id)).toEqual(held)
})

it.each([false, true])(
  '拉取有类型的跨表记录只挂起双方版本，重开仍可核对（已有同类 %s）',
  async (existing) => {
    const id = 'typed-collision'
    const subject = { id, name: '原科目', _rev: 1 }
    const task = { id, title: '原任务', _rev: 2 }
    const cloud = pulledTask(id, 3)
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    await db.subjects.put(subject)
    if (existing) await db.tasks.put(task)
    await db.kv.put({ key: 'normal', value: '本机草稿' })
    syncApi.records.mockResolvedValueOnce({ records: [cloud, pulledTask('normal', 5)], cursor: 14 })
    await syncNow()
    expect(await db.subjects.get(id)).toEqual(subject)
    expect(await db.tasks.get(id)).toEqual(existing ? task : undefined)
    expect(await db.tasks.get('normal')).toMatchObject({ _rev: 5 })
    expect((await db.kv.get('normal')).value).toBe('本机草稿')
    expect((await db.syncMeta.get('pullCursor')).value).toBe(14)
    const held = await db.syncMeta.get('conflict:' + id)
    expect(held.value).toMatchObject({
      id,
      serverRecord: cloud.record,
      serverRevision: 3,
      ambiguousTypes: true,
    })
    resetSyncRuntime()
    db.close()
    await db.open()
    await syncNow()
    for (const choice of ['local', 'cloud'])
      expect(await resolveConflict(id, choice)).toBe('copies')
    expect(await db.syncMeta.get('conflict:' + id)).toEqual(held)
    expect(await db.outbox.count()).toBe(0)
  },
)

it('首轮预拉取遇到同编号的本机任务与云端个人资料，保留本机并且不误入队', async () => {
  const id = 'profile'
  const task = { id, title: '原任务' }
  await db.tasks.put(task)
  const record = { id, type: 'profile', key: id, value: { nickname: '云端资料' } }
  syncApi.records.mockResolvedValueOnce({ records: [{ id, revision: 2, record }], cursor: 4 })
  await syncNow()
  expect(await db.kv.get(id)).toBeUndefined()
  expect(await db.tasks.get(id)).toEqual(task)
  expect((await db.syncMeta.get('conflict:profile')).value).toMatchObject({
    serverRecord: record,
    ambiguousTypes: true,
  })
  expect(await db.outbox.count()).toBe(0)
})

it.each([
  ['dueDate', '2027-02-29'],
  ['estimatedMin', -1],
  ['title', '题'.repeat(201)],
  ['revision', 1],
  ['userId', 31],
  ['done', 'false'],
])('任务副本 %s 无效时不得用它覆盖有效原件', async (field, value) => {
  const { id, items } = await divergentCopies()
  await db.outbox.update(items[1].id, { ['record.' + field]: value })
  const before = await db.outbox.toArray()
  const original = await db.tasks.get(id)
  const [group] = await inspectLocalCopies(db)
  expect(await resolveLocalCopy(localAccountScope(), group, items[1].id)).toBe(false)
  expect(group.rows).toBeUndefined()
  expect(await db.outbox.toArray()).toEqual(before)
  expect(await db.tasks.get(id)).toEqual(original)
})

it.each(['ack', 'conflict'])('迟到的 %s 不能按复用的版本标记覆盖另一份科目正文', async (result) => {
  const id = 'subject-reused-version'
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('subjects', { id, name: '原科目', _rev: 2 })
  await writeRecord('tasks', { id: 'other-task', title: '独立任务' })
  const [sent] = await db.outbox.toArray()
  const local = { id, name: '离线修改', _rev: 2 }
  const changed = { ...sent, record: { ...sent.record, name: local.name } }
  syncApi.commands.mockImplementationOnce(async (_, changes) => {
    await db.subjects.put(local)
    await db.outbox.put(changed)
    if (result === 'conflict')
      throw { code: 40902, data: { conflicts: [{ id, revision: 4, record: null }] } }
    return ack(changes)
  })
  const synced = await syncNow()
  db.close()
  await db.open()
  expect(await db.subjects.get(id)).toEqual(local)
  expect(await db.outbox.get(sent.id)).toEqual(changed)
  expect(await db.syncMeta.get('conflict:' + id)).toBeUndefined()
  expect(synced).toBe(false)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  if (result === 'ack') expect((await db.tasks.get('other-task'))._rev).toBe(1)
})

it.each(['same', 'new'])('原命令重放不能回退另一修订版的错题或队列（%s 标记）', async (token) => {
  const id = 'mistake-replayed'
  const local = { id, content: '错题', _rev: 7 }
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('mistakes', { ...local, _rev: 2 })
  syncApi.commands.mockRejectedValueOnce(new Error('response lost'))
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  expect(await syncNow()).toBe(false)
  const [sent] = await db.outbox.toArray()
  const changed = {
    ...sent,
    expectedRevision: 7,
    version: token === 'same' ? sent.version : 'other',
  }
  await db.mistakes.put(local)
  await db.outbox.put(changed)
  db.close()
  await db.open()
  const synced = await syncNow()
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
  expect(await db.mistakes.get(id)).toEqual(local)
  expect(await db.outbox.toArray()).toEqual([changed])
  expect(synced).toBe(false)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(await syncNow()).toBe(true)
  expect((await db.mistakes.get(id))._rev).toBe(8)
})

async function pendingLegacyTasks(extra) {
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await writeRecord('tasks', { id: 'old', title: '原始版本', ...extra })
  await writeRecord('tasks', { id: 'good', title: '正常任务' })
  const items = await db.outbox.toArray()
  const saved = { key: 'pendingLearningCommand', value: { operationId: 'old-command', items } }
  await db.syncMeta.put(saved)
  return { items, saved }
}

it('含受保护字段的历史命令先原样重试，明确拒绝后只重发正常项', async () => {
  const { items, saved } = await pendingLegacyTasks({ revision: 4 })
  const refuse = { status: 400, code: 40004, message: '记录包含受保护字段' }
  syncApi.commands.mockRejectedValueOnce(new Error('offline')).mockRejectedValueOnce(refuse)
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  expect(await syncNow()).toBe(false)
  expect(await db.syncMeta.get(saved.key)).toEqual(saved)
  expect(await db.outbox.toArray()).toEqual(items)
  db.close()
  await db.open()
  expect(await syncNow()).toBe(false)
  const calls = syncApi.commands.mock.calls
  expect(calls[0]).toEqual([
    'old-command',
    items.map(({ recordId: id, record, expectedRevision }) => ({ id, record, expectedRevision })),
  ])
  expect(calls[1]).toEqual(calls[0])
  expect(calls).toHaveLength(3)
  expect(calls[2][0]).not.toBe('old-command')
  expect(calls[2][1].map((row) => row.id)).toEqual(['good'])
  expect(await db.syncMeta.get(saved.key)).toBeUndefined()
  expect(await db.outbox.toArray()).toEqual([items[0]])
  expect(await db.tasks.get('old')).toEqual({ id: 'old', title: '原始版本', revision: 4 })
  expect(await db.tasks.get('good')).toMatchObject({ _rev: 1 })
})

it.each([
  ['记录内容无效', { revision: 4 }],
  ['记录包含受保护字段', { details: { revision: 4 } }],
])('拒绝信息与原始命令不匹配时保留历史命令（%s）', async (message, extra) => {
  const { items, saved } = await pendingLegacyTasks(extra)
  syncApi.commands.mockRejectedValueOnce({ status: 400, code: 40004, message })
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect(await db.syncMeta.get(saved.key)).toEqual(saved)
  expect(await db.outbox.toArray()).toEqual(items)
})

async function mistakeVersions() {
  const id = 'offline-mistake'
  const original = {
    id,
    content: '求极限',
    reason: 'method',
    idea: '比较阶数',
    images: [],
    answerImages: [],
    stage: 0,
    mastered: 0,
    nextReviewAt: 1800000000000,
    history: [],
  }
  const other = {
    ...original,
    analysis: '先做等价替换',
    stage: 1,
    nextReviewAt: 1800001800000,
    history: [
      { date: '2027-01-15', at: 1800000000000, fromStage: 0, remembered: true, intervalMinutes: 5 },
    ],
  }
  await db.mistakes.put(original)
  await db.outbox.bulkAdd(
    [original, other].map((record, i) => ({
      recordId: id,
      type: 'mistake',
      expectedRevision: 0,
      record: { ...record, type: 'mistake' },
      version: 'mistake-' + i,
      createdAt: i,
    })),
  )
  return { id, original, other, rows: await db.outbox.toArray() }
}

it.each(['original', 'alternate', 'deleted'])(
  '核对离线错题并重开，只提交选中的 %s',
  async (choice) => {
    const { id, original, other, rows } = await mistakeVersions()
    if (choice === 'deleted') await enqueueDelete('mistakes', id)
    const [group] = await inspectLocalCopies(db)
    expect(group).toMatchObject({ type: 'mistake', current: rows[0].id })
    const selected = choice === 'alternate' ? other : choice === 'deleted' ? null : original
    expect(
      await resolveLocalCopy(localAccountScope(), group, rows[choice === 'alternate' ? 1 : 0].id),
    ).toBe(true)
    resetSyncRuntime()
    db.close()
    await db.open()
    expect(await db.mistakes.get(id)).toEqual(selected ?? undefined)
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, expectedRevision: 0, record: selected && { ...selected, type: 'mistake' } },
    ])
    expect(await db.outbox.count()).toBe(0)
    expect(await db.mistakes.get(id)).toEqual(selected ? { ...selected, _rev: 1 } : undefined)
  },
)

it.each([
  'images',
  'answerImages',
  'unknown',
  'history',
  'date',
  'text',
  'stage',
  'other',
  'attachment',
  'late-review',
])('错题核对遇到 %s 变化时保留整组和本机数据', async (change) => {
  const { id, rows } = await mistakeVersions()
  const [snapshot] = await inspectLocalCopies(db)
  expect(snapshot.rows).toHaveLength(2)
  const patch = {
    unknown: { extra: '不可隐藏的字段' },
    history: { history: [{ remembered: 'false' }] },
    date: { nextReviewAt: '2027-01-01' },
    text: { content: '  ' },
    stage: { stage: 999 },
    attachment: { answerImages: ['mistake/31/old.jpg'] },
  }
  if (['images', 'answerImages'].includes(change))
    await db.mistakes.update(id, { [change]: [new Blob(['original'])] })
  else if (change === 'other') await db.tasks.put({ id, title: '同编号任务' })
  else if (change === 'late-review') await db.mistakes.update(id, { nextReviewAt: 1800000010000 })
  else await db.outbox.update(rows[1].id, { record: { ...rows[1].record, ...patch[change] } })
  const before = await db.outbox.toArray()
  expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
  expect(await resolveLocalCopy(localAccountScope(), snapshot, rows[1].id)).toBe(false)
  expect(await db.outbox.toArray()).toEqual(before)
  const live = await db.mistakes.get(id)
  expect(live.content).toBe('求极限')
  if (['images', 'answerImages'].includes(change))
    expect(await live[change][0].text()).toBe('original')
})

async function pictureVersions() {
  const { id, original, rows } = await mistakeVersions()
  const question = 'mistake/31/' + 'a'.repeat(32) + '.jpg'
  const answer = 'mistake/31/' + 'b'.repeat(32) + '.jpg'
  await db.mistakes.put({ ...original, content: '', images: [question] })
  await db.outbox.update(rows[0].id, { 'record.content': '', 'record.images': [question] })
  await db.outbox.update(rows[1].id, { 'record.answerImages': [answer] })
  return { id, rows, question, answer }
}

it('含图错题必须先核对所有版本的题图和解析图，重开只同步已确认的版本', async () => {
  const { id, rows, question, answer } = await pictureVersions()
  const [group] = await inspectLocalCopies(db)
  expect(group.imageKeys).toEqual([question, answer])
  const scope = localAccountScope()
  const before = await db.outbox.toArray()
  for (const keys of [undefined, [answer], [question, question]]) {
    expect(await resolveLocalCopy(scope, group, rows[1].id, keys)).toBe(false)
    expect(await db.outbox.toArray()).toEqual(before)
  }
  expect(await resolveLocalCopy(scope, group, rows[1].id, [question, answer])).toBe(true)
  db.close()
  await db.open()
  expect(await db.mistakes.get(id)).toMatchObject({
    content: '求极限',
    images: [],
    answerImages: [answer],
  })
  expect(await syncNow()).toBe(true)
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  expect(syncApi.commands.mock.calls[0][1]).toEqual([
    { id, expectedRevision: 0, record: before[1].record },
  ])
})
it.each(['foreign', 'external', 'pending', 'replaced', 'blank', 'over-limit'])(
  '核对时错题图片 %s 不得沿用旧选择',
  async (change) => {
    const { id, rows, question, answer } = await pictureVersions()
    const [group] = await inspectLocalCopies(db)
    expect(group.rows).toHaveLength(2)
    const changed = {
      foreign: answer.replace('/31/', '/32/'),
      external: 'https://example.test/image.jpg',
      replaced: answer.replaceAll('b', 'c'),
      blank: '',
    }
    if (change === 'pending')
      await db.mistakes.update(id, { answerImages: [new Blob(['pending'])] })
    else
      await db.outbox.update(rows[1].id, {
        'record.answerImages': change === 'over-limit' ? Array(10).fill(answer) : [changed[change]],
      })
    const before = await db.outbox.toArray()
    if (change !== 'replaced') expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
    expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id, [question, answer])).toBe(
      false,
    )
    expect(await db.outbox.toArray()).toEqual(before)
    expect((await db.mistakes.get(id)).images).toEqual([question])
  },
)

async function localPictureVersions() {
  const { id, original, rows } = await mistakeVersions()
  const local = (text) => new Blob([text], { type: 'image/jpeg' })
  const key = 'mistake/31/' + 'a'.repeat(32) + '.jpg'
  await db.mistakes.put({
    ...original,
    content: '',
    images: [local('question')],
    answerImages: [key, local('answer')],
  })
  await db.outbox.update(rows[0].id, { 'record.content': '', 'record.answerImages': [key] })
  const [group] = await inspectLocalCopies(db)
  return { id, group, rows, local, key }
}

it.each(['current', 'other'])('未上传题图只在核对本机原件并确认 %s 后处理', async (choice) => {
  const { id, group, rows, key } = await localPictureVersions()
  expect(group.current).toBe(rows[0].id)
  const [question, remote, answer] = group.imageKeys
  expect(await question.text()).toBe('question')
  expect(await answer.text()).toBe('answer')
  expect(remote).toBe(key)
  await syncNow()
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  expect(syncApi.commands).not.toHaveBeenCalled()
  const selected = rows[choice === 'current' ? 0 : 1]
  expect(await resolveLocalCopy(localAccountScope(), group, selected.id, group.imageKeys)).toBe(
    true,
  )
  db.close()
  await db.open()
  const saved = await db.mistakes.get(id)
  const queued = await db.outbox.toArray()
  expect(queued).toHaveLength(1)
  expect(queued[0].record.images).toEqual([])
  if (choice === 'current') {
    expect(await saved.images[0].text()).toBe('question')
    expect(await saved.answerImages[1].text()).toBe('answer')
    expect(queued[0].record.answerImages).toEqual([key])
    const uploaded = [
      key.replaceAll('a'.repeat(32), 'b'.repeat(32)),
      key.replaceAll('a'.repeat(32), 'c'.repeat(32)),
    ]
    for (const value of uploaded) attachmentApi.uploadImage.mockResolvedValueOnce({ key: value })
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[0][1][0].record).toMatchObject({
      images: [uploaded[0]],
      answerImages: [key, uploaded[1]],
    })
  } else {
    expect(saved.images).toEqual([])
    expect(await syncNow()).toBe(true)
    expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
    expect(syncApi.commands.mock.calls[0][1][0].record).toEqual(selected.record)
  }
})

it.each(['same-size', 'not-viewed', 'wrong-file', 'duplicate', 'held', 'broken', 'queued-blob'])(
  '未上传题图遇到 %s 时保留所有本机版本',
  async (reason) => {
    const { id, group, rows, local } = await localPictureVersions()
    expect(group.rows).toHaveLength(2)
    const seen = [...group.imageKeys]
    if (reason === 'same-size') await db.mistakes.update(id, { images: [local('replaced')] })
    if (reason === 'not-viewed') seen.shift()
    if (reason === 'wrong-file') seen[0] = local('replaced')
    if (reason === 'duplicate')
      await db.outbox.update(rows[1].id, { record: (await db.outbox.get(rows[0].id)).record })
    if (reason === 'held') await db.syncMeta.put({ key: 'conflict:' + id, value: { id } })
    if (reason === 'broken') await db.mistakes.update(id, { images: [local('')] })
    if (reason === 'queued-blob')
      await db.outbox.update(rows[1].id, { 'record.images': [local('untracked')] })
    const before = await db.outbox.toArray()
    expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id, seen)).toBe(false)
    expect(await db.outbox.toArray()).toEqual(before)
    expect(await (await db.mistakes.get(id)).answerImages[1].text()).toBe('answer')
  },
)

async function sessionVersions() {
  const id = 'offline-session'
  const startedAt = Date.UTC(2026, 0, 2, 15, 58)
  const first = {
    id,
    startedAt,
    endedAt: startedAt + 630000,
    date: '2026-01-02',
    actualSec: 600,
    pauseAccum: 30000,
    maxPauseMs: 30000,
    mode: 'stopwatch',
    plannedMin: 0,
    status: 'done',
    end_reason: 'completed',
    subjectId: 'math',
    learningContent: '二重积分',
    note: '第一份记录',
  }
  const second = {
    ...first,
    mode: 'timer',
    plannedMin: 25,
    status: 'quit',
    end_reason: 'abandoned',
    actualSec: 300,
    endedAt: startedAt + 330000,
    note: '第二份记录',
  }
  await db.sessions.put(first)
  await db.outbox.bulkAdd(
    [first, second].map((row, index) => ({
      recordId: id,
      type: 'session',
      expectedRevision: 0,
      record: { ...row, type: 'session' },
      version: 'local-' + index,
      createdAt: index,
    })),
  )
  return { id, first, second, rows: await db.outbox.toArray() }
}

it.each(['current', 'other', 'delete'])(
  '专注副本 %s 经断网重开和用户选择后只同步一次',
  async (choice) => {
    const { id, first, second, rows } = await sessionVersions()
    await patchRecord('sessions', id, { note: '断网订正' })
    if (choice === 'delete') await enqueueDelete('sessions', id)
    resetSyncRuntime()
    db.close()
    await db.open()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).not.toHaveBeenCalled()
    const [group] = await inspectLocalCopies(db)
    expect(group).toMatchObject({ type: 'session', current: rows[0].id })
    expect(group.rows[1].record).toEqual(rows[1].record)
    const expected =
      choice === 'other' ? second : choice === 'current' ? { ...first, note: '断网订正' } : null
    expect(
      await resolveLocalCopy(localAccountScope(), group, rows[choice === 'other' ? 1 : 0].id),
    ).toBe(true)
    expect(await db.sessions.get(id)).toEqual(expected ?? undefined)
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands).toHaveBeenCalledTimes(1)
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, expectedRevision: 0, record: expected && { ...expected, type: 'session' } },
    ])
    expect(await db.outbox.count()).toBe(0)
  },
)

it.each([
  { actualSec: 301 },
  { startedAt: 0 },
  { endedAt: Date.now() + 3600000 },
  { mode: 'timer', plannedMin: 0 },
  { pauseAccum: 400000 },
  { maxPauseMs: 1800000 },
  { date: '2026-01-03' },
  { status: 'running' },
  { end_reason: 'pause_timeout' },
  { unknown: '未展示的原始信息' },
  { conflict_flag: true },
  { note: { text: '旧记录' } },
])('存在无法确认的专注信息 %j 时禁止丢弃其他版本', async (patch) => {
  const { rows } = await sessionVersions()
  const [snapshot] = await inspectLocalCopies(db)
  expect(snapshot.rows).toHaveLength(2)
  await db.outbox.update(rows[1].id, { record: { ...rows[1].record, ...patch } })
  const before = await db.outbox.toArray()
  expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
  expect(await resolveLocalCopy(localAccountScope(), snapshot, rows[0].id)).toBe(false)
  expect(await db.outbox.toArray()).toEqual(before)
})

it('核对期间另一窗口更改专注记录后不得使用过期选择', async () => {
  const { id, rows } = await sessionVersions()
  const [snapshot] = await inspectLocalCopies(db)
  await patchRecord('sessions', id, { note: '新批注' })
  expect(await resolveLocalCopy(localAccountScope(), snapshot, rows[1].id)).toBe(false)
  expect((await db.sessions.get(id)).note).toBe('新批注')
  expect(await db.outbox.count()).toBe(2)
})

it('确认专注副本时又发现同编号计时快照，保留计时和全部记录', async () => {
  const { id, rows } = await sessionVersions()
  const [snapshot] = await inspectLocalCopies(db)
  const timer = JSON.stringify({ id, startedAt: Date.now() })
  localStorage.setItem(currentKey(), timer)
  expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
  expect(await resolveLocalCopy(localAccountScope(), snapshot, rows[1].id)).toBe(false)
  expect(localStorage.getItem(currentKey())).toBe(timer)
  expect(await db.outbox.count()).toBe(2)
})

async function settingVersions(type) {
  const profile = type === 'profile'
  const id = profile ? 'profile' : 'learning-settings'
  const base = profile
    ? { nickname: '离线旧名', notify_enabled: true, daily_goal_min: 45, signature: '保持专注' }
    : {
        bulletEnabled: true,
        bulletText: '按时复习',
        focusMin: 25,
        shortBreakMin: 5,
        longBreakMin: 15,
        longBreakEvery: 4,
        majorTrack: 'stem',
        planningBudgetMin: 120,
      }
  const alternate = profile
    ? { ...base, nickname: '另一窗口', notify_enabled: false, signature: '' }
    : { ...base, focusMin: 45, bulletText: '', bulletEnabled: false }
  const row = { id, key: id, syncType: type, value: base, updatedAt: 1767369480000 }
  const other = { ...row, value: alternate }
  await db.kv.put(row)
  await db.outbox.bulkAdd(
    [row, other].map((record, index) => ({
      type,
      recordId: id,
      expectedRevision: 0,
      record: { ...record, type },
      version: 'setting-' + index,
      createdAt: index,
    })),
  )
  return { id, row, other, rows: await db.outbox.toArray() }
}

for (const type of ['preferences', 'profile']) {
  it(type + ' 断线编辑和重开后核对完整版本，仅提交明确选择的内容', async () => {
    const { id, row, other, rows } = await settingVersions(type)
    const patch = type === 'profile' ? { nickname: '本机新名' } : { focusMin: 50 }
    await writeRecord('kv', { ...row, value: { ...row.value, ...patch } })
    resetSyncRuntime()
    db.close()
    await db.open()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).not.toHaveBeenCalled()
    const [group] = await inspectLocalCopies(db)
    expect(group.current).toBe(rows[0].id)
    expect(group.rows[0].record.value).toMatchObject(patch)
    expect(group.rows[1].record).toEqual(rows[1].record)
    expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id)).toBe(true)
    expect(await db.kv.get(id)).toEqual(other)
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, expectedRevision: 0, record: rows[1].record },
    ])
    expect(await db.outbox.count()).toBe(0)
    expect((await db.kv.get(id))._rev).toBe(1)
  })
  it.each([
    'invalid',
    'unknown',
    'wrong-type',
    'null',
    'rejected',
    'tombstone',
    'table',
    'partial',
    'stale',
    'sent',
  ])(type + ' 遇到 %s 时不得覆盖现有个人数据', async (change) => {
    const { id, row, rows } = await settingVersions(type)
    const [snapshot] = await inspectLocalCopies(db)
    expect(snapshot.rows).toHaveLength(2)
    const isProfile = type === 'profile'
    const value = { ...rows[1].record.value }
    if (change === 'invalid')
      Object.assign(value, isProfile ? { daily_goal_min: 0 } : { focusMin: 999 })
    if (change === 'unknown') value.unknown = '不可丢弃'
    if (change === 'null') value[isProfile ? 'signature' : 'planningBudgetMin'] = null
    if (change === 'partial') delete value[isProfile ? 'signature' : 'focusMin']
    if (change === 'rejected')
      await db.outbox.update(rows[1].id, { [type + 'Issue']: isProfile ? ['nickname'] : true })
    else if (change === 'wrong-type')
      await db.outbox.update(rows[1].id, {
        'record.syncType': isProfile ? 'preferences' : 'profile',
      })
    else if (change === 'tombstone') await db.outbox.update(rows[1].id, { record: null })
    else if (change === 'table') await db.tasks.put({ id, title: '已占用' })
    else if (change === 'stale') await writeRecord('kv', { ...row, updatedAt: row.updatedAt + 1 })
    else if (change === 'sent')
      await db.syncMeta.put({
        key: 'pendingLearningCommand',
        value: { operationId: 'sent', items: [rows[0]] },
      })
    else await db.outbox.update(rows[1].id, { 'record.value': value })
    const before = await db.outbox.toArray()
    const live = await db.kv.get(id)
    if (change !== 'stale') expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
    expect(await resolveLocalCopy(localAccountScope(), snapshot, rows[1].id)).toBe(false)
    expect(await db.kv.get(id)).toEqual(live)
    expect(await db.outbox.toArray()).toEqual(before)
  })
}

async function linkedVersions(type) {
  const init = {
    task: divergentCopies,
    subject: () => offlineVersions(type),
    timeNode: () => offlineVersions(type),
    mistake: mistakeVersions,
    session: sessionVersions,
    profile: () => settingVersions(type),
    preferences: () => settingVersions(type),
  }
  const table = {
    task: 'tasks',
    subject: 'subjects',
    timeNode: 'timeNodes',
    mistake: 'mistakes',
    session: 'sessions',
    profile: 'kv',
    preferences: 'kv',
  }[type]
  const { id } = await init[type]()
  await db[table].update(id, { _rev: 4 })
  await db.outbox.where('recordId').equals(id).modify({ expectedRevision: 4 })
  return { id, table, rows: await db.outbox.toArray() }
}

it.each(['task', 'subject', 'timeNode', 'mistake', 'session', 'profile', 'preferences'])(
  '同一云端版本的 %s 分歧核对后按原修订提交',
  async (type) => {
    const { id, table, rows } = await linkedVersions(type)
    const [group] = await inspectLocalCopies(db)
    expect(group.current).toBe(rows[0].id)
    expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id)).toBe(true)
    db.close()
    await db.open()
    expect((await db[table].get(id))._rev).toBe(4)
    const queued = await db.outbox.toArray()
    expect(queued).toHaveLength(1)
    expect(queued[0].expectedRevision).toBe(4)
    expect(queued[0].record).not.toHaveProperty('_rev')
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, expectedRevision: 4, record: rows[1].record },
    ])
    expect((await db[table].get(id))._rev).toBe(5)
  },
)

it.each(['different-base', 'missing-revision', 'newer-live', 'same-content-new-revision'])(
  '同源版本确认遇到 %s 时不能覆盖',
  async (reason) => {
    const { id, table, rows } = await linkedVersions('subject')
    const [group] = await inspectLocalCopies(db)
    expect(group.rows).toHaveLength(2)
    if (reason === 'different-base') await db.outbox.update(rows[1].id, { expectedRevision: 3 })
    else if (reason === 'missing-revision') await db[table].update(id, { _rev: undefined })
    else {
      await db[table].update(id, { _rev: 5 })
      if (reason === 'same-content-new-revision')
        await db.outbox.where('recordId').equals(id).modify({ expectedRevision: 5 })
    }
    const before = await db.outbox.toArray()
    if (reason !== 'same-content-new-revision')
      expect((await inspectLocalCopies(db))[0].rows).toBeUndefined()
    expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id)).toBe(false)
    expect(await db.outbox.toArray()).toEqual(before)
  },
)

it.each(['keep-deletion', 'restore-other'])(
  '同一云端版本的本机删除可以明确选择 %s',
  async (choice) => {
    const { id, rows } = await linkedVersions('task')
    await enqueueDelete('tasks', id)
    const [group] = await inspectLocalCopies(db)
    expect(group.current).toBe(rows[0].id)
    expect(group.rows[0].record).toBeNull()
    const index = choice === 'keep-deletion' ? 0 : 1
    expect(await resolveLocalCopy(localAccountScope(), group, rows[index].id)).toBe(true)
    if (index) expect((await db.tasks.get(id))._rev).toBe(4)
    else expect(await db.tasks.get(id)).toBeUndefined()
    await syncNow()
    expect(syncApi.commands.mock.calls[0][1]).toEqual([
      { id, expectedRevision: 4, record: index ? rows[1].record : null },
    ])
  },
)

it('确认后云端又有更新时保留所选内容，等用户处理新的云端版本', async () => {
  const { id, rows } = await linkedVersions('task')
  const [group] = await inspectLocalCopies(db)
  expect(await resolveLocalCopy(localAccountScope(), group, rows[1].id)).toBe(true)
  syncApi.commands.mockRejectedValueOnce({ code: 40902, data: { conflicts: [pulledTask(id, 5)] } })
  await syncNow()
  expect(syncState.pendingConflicts[0]).toMatchObject({
    expectedRevision: 4,
    serverRevision: 5,
    localRecord: rows[1].record,
  })
  expect((await db.tasks.get(id)).title).toBe(rows[1].record.title)
  await resolveConflict(id, 'local')
  await syncNow()
  expect(syncApi.commands.mock.calls[1][1]).toEqual([
    { id, expectedRevision: 5, record: rows[1].record },
  ])
  expect((await db.tasks.get(id))._rev).toBe(6)
})

it('云端冲突产生后追加的未上传原图不会因采用云端而丢失', async () => {
  const id = 'held-picture'
  await writeRecord('mistakes', { id, content: '待核对', images: [] })
  const remote = { id, type: 'mistake', content: '云端题目' }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id, revision: 2, record: remote }] },
  })
  await syncNow()
  await patchRecord('mistakes', id, { images: [new Blob(['local'], { type: 'image/jpeg' })] })
  expect(await resolveConflict(id, 'cloud')).toBe('originals')
  expect(await (await db.mistakes.get(id)).images[0].text()).toBe('local')
  expect(await db.syncMeta.get('conflict:' + id)).toBeTruthy()
  await resolveConflict(id, 'local')
  const key = 'mistake/31/' + 'a'.repeat(32) + '.jpg'
  attachmentApi.uploadImage.mockResolvedValueOnce({ key })
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[1][1][0]).toMatchObject({
    id,
    expectedRevision: 2,
    record: { images: [key] },
  })
})

const backups = () => db.syncMeta.where('key').startsWith('mistakeUpload:').primaryKeys()
const reopenAfterDisconnect = async () => {
  resetSyncRuntime()
  db.close()
  await db.open()
}

it.each(['images', 'answerImages'])(
  '另一设备回收 %s 后重启，自动用原件补传并保留位置',
  async (field) => {
    const original = new Blob(['saved pixels'], { type: 'image/png' })
    await writeRecord('mistakes', { id: 'offline', [field]: ['already-bound', original], _rev: 4 })
    attachmentApi.uploadImage
      .mockReset()
      .mockResolvedValueOnce({ key: 'expired' })
      .mockResolvedValueOnce({ key: 'recovered' })
    syncApi.commands.mockRejectedValueOnce(new Error('network before commit'))
    expect(await syncNow()).toBe(false)
    const pending = syncApi.commands.mock.calls[0]
    expect(pending[1][0].record[field]).toEqual(['already-bound', 'expired'])
    await reopenAfterDisconnect()
    syncApi.commands.mockImplementationOnce(async (op) => {
      throw invalidImages(op, ['offline'])
    })
    await syncNow()
    expect(syncApi.commands.mock.calls[1]).toEqual(pending)
    await reopenAfterDisconnect()
    await syncNow()
    expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(2)
    const [file, biz, slot] = attachmentApi.uploadImage.mock.calls[1]
    expect([await file.text(), file.type, biz, slot]).toEqual([
      'saved pixels',
      'image/png',
      'mistake',
      field + ':1:offline',
    ])
    expect(syncApi.commands.mock.calls[2][0]).not.toBe(pending[0])
    expect(syncApi.commands.mock.calls[2][1][0].record[field]).toEqual([
      'already-bound',
      'recovered',
    ])
    expect((await db.mistakes.get('offline'))._rev).toBe(5)
    expect(await db.outbox.count()).toBe(0)
    expect(await backups()).toEqual([])
  },
)
it('补传再次断网仍保留两组原件，已存在的键不变，其他记录继续提交', async () => {
  await writeRecord('mistakes', {
    id: 'mixed',
    images: [new Blob(['q'])],
    answerImages: [new Blob(['a'])],
  })
  await writeRecord('tasks', { id: 'other', title: '独立同步' })
  attachmentApi.uploadImage
    .mockReset()
    .mockResolvedValueOnce({ key: 'q1' })
    .mockResolvedValueOnce({ key: 'a1' })
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, ['mixed'])
  })
  await syncNow()
  expect((await db.tasks.get('other'))._rev).toBe(1)
  expect(await backups()).toHaveLength(1)
  attachmentApi.uploadImage.mockRejectedValueOnce(new Error('offline again'))
  await syncNow()
  await reopenAfterDisconnect()
  attachmentApi.uploadImage.mockImplementation(async (file) => ({
    key: (await file.text()) === 'q' ? 'q1' : 'a2',
  }))
  await syncNow()
  expect(await db.mistakes.get('mixed')).toMatchObject({
    _rev: 1,
    images: ['q1'],
    answerImages: ['a2'],
  })
  expect(await backups()).toEqual([])
})
it('收到过期图片拒绝后本机已换图，迟到的补传不得覆盖新编辑', async () => {
  await writeRecord('mistakes', { id: 'edited', images: [new Blob(['q'])] })
  attachmentApi.uploadImage.mockReset().mockResolvedValueOnce({ key: 'old' })
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, ['edited'])
  })
  await syncNow()
  attachmentApi.uploadImage.mockImplementationOnce(async () => {
    await patchRecord('mistakes', 'edited', { images: ['user-edit'] })
    return { key: 'too-late' }
  })
  await syncNow()
  expect((await db.mistakes.get('edited')).images).toEqual(['user-edit'])
  expect(await backups()).toEqual([])
})
it('没有失效的待绑定键时停止重复补传，不丢弃其他无法恢复的引用', async () => {
  await writeRecord('mistakes', { id: 'orphan', images: ['missing-legacy', new Blob(['q'])] })
  attachmentApi.uploadImage.mockReset().mockResolvedValue({ key: 'still-present' })
  syncApi.commands.mockImplementation(async (op) => {
    throw invalidImages(op, ['orphan'])
  })
  for (let i = 0; i < 4; i++) await syncNow()
  expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(2)
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect((await db.mistakes.get('orphan')).images).toEqual(['missing-legacy', 'still-present'])
  await enqueueDelete('mistakes', 'orphan')
  await syncNow()
  expect(await backups()).toEqual([])
})

it('原图补传期间切换账号，迟到回执不写入两边，切回后仍可重试', async () => {
  await writeRecord('mistakes', { id: 'switch', images: [new Blob(['private'])] })
  attachmentApi.uploadImage.mockReset().mockResolvedValueOnce({ key: 'expired' })
  syncApi.commands.mockImplementationOnce(async (op) => {
    throw invalidImages(op, ['switch'])
  })
  await syncNow()
  attachmentApi.uploadImage.mockImplementationOnce(async () => {
    await activateAccount(32)
    return { key: 'late' }
  })
  try {
    expect(await syncNow()).toBe(false)
    expect(await db.mistakes.count()).toBe(0)
    expect(await db.outbox.count()).toBe(0)
    expect(await backups()).toEqual([])
    expect(syncApi.commands).toHaveBeenCalledTimes(1)
  } finally {
    await db.delete()
    await activateAccount(31)
  }
  expect((await db.mistakes.get('switch')).images).toEqual(['expired'])
  attachmentApi.uploadImage.mockImplementationOnce(async (file) => ({
    key: (await file.text()) === 'private' ? 'recovered' : 'wrong',
  }))
  await syncNow()
  expect((await db.mistakes.get('switch')).images).toEqual(['recovered'])
  expect(await backups()).toEqual([])
})

it('上传回执缺少有效键时不覆盖本机原图，也不发送空引用', async () => {
  await writeRecord('mistakes', { id: 'empty', images: [new Blob(['preserved'])] })
  attachmentApi.uploadImage.mockReset().mockResolvedValueOnce({ key: ' ' })
  await syncNow()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await (await db.mistakes.get('empty')).images[0].text()).toBe('preserved')
})
