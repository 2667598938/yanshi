import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db } from '../src/db'
import { syncApi } from '../src/api'
import {
  writeRecord,
  patchRecord,
  enqueueDelete,
  syncNow,
  syncState,
  resetSyncRuntime,
  initSyncForUser,
  resolveConflict,
} from '../src/sync/engine'

vi.mock('../src/api', () => ({
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: {},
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
