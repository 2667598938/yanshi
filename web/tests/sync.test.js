import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { db } from '../src/platform/db'
import { syncApi, attachmentApi } from '../src/api'
import {
  enqueueRecord,
  initSyncForUser,
  syncNow,
  resetSyncRuntime,
  syncState,
  waitForSync,
} from '../src/platform/sync/engine'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import {
  useLearningSettingsStore,
  DEFAULT_LEARNING_SETTINGS,
} from '../src/features/study/stores/learningSettings'
import { DEFAULT_SUBJECTS } from '../src/features/study/data/subjects'

vi.mock('../src/api', () => ({
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true }),
}))
vi.mock('../src/platform/sync/community', () => ({ flushCommunity: vi.fn() }))
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await db.open()
  syncApi.commands.mockResolvedValue({ changed: [] })
  syncApi.records.mockResolvedValue({ records: [] })
})
afterEach(async () => {
  resetSyncRuntime()
  vi.clearAllTimers()
  await db.delete()
})

it('已失败的完整偏好批次可原样重试，保留任务并继续后续同步', async () => {
  const task = { id: 'prefs-mixed-task', title: '保留待同步任务' }
  await db.tasks.put(task)
  await enqueueRecord('tasks', task)
  await useLearningSettingsStore().save({ ...DEFAULT_LEARNING_SETTINGS, bulletText: '本人寄语' })
  syncApi.commands.mockRejectedValueOnce({ status: 400, code: 40004, message: '个人设置内容无效' })
  expect(await syncNow()).toBe(false)
  const first = syncApi.commands.mock.calls[0]
  expect(first[1].find((c) => c.id === 'learning-settings').record.value.bulletText).toBe(
    '本人寄语',
  )
  expect(await db.outbox.count()).toBe(2)
  syncApi.commands.mockImplementation(async (_op, changes) => ({
    changed: changes.map((c) => ({ ...c, revision: 1 })),
  }))
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls[1]).toEqual(first)
  expect((await db.tasks.get(task.id))._rev).toBe(1)
  expect(await db.outbox.count()).toBe(0)
  await db.tasks.put({ id: 'after-recovery', title: '后续任务' })
  await enqueueRecord('tasks', { id: 'after-recovery', title: '后续任务' })
  expect(await syncNow()).toBe(true)
  expect((await db.tasks.get('after-recovery'))._rev).toBe(1)
})

it('图片失败时保留队列并阻止不完整记录推送/回拉覆盖；重试后整条同步', async () => {
  const row = {
    id: 'm',
    images: [new Blob(['q']), new Blob(['q2'])],
    answerImages: [new Blob(['a'])],
  }
  await db.mistakes.add(row)
  await enqueueRecord('mistakes', row)
  attachmentApi.uploadImage.mockRejectedValue(new Error('offline'))
  syncApi.records.mockResolvedValue({
    records: [
      { id: 'm', revision: 1, record: { id: 'm', type: 'mistake', images: [], answerImages: [] } },
    ],
  })
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.outbox.count()).toBe(1)
  expect((await db.mistakes.get('m')).images).toHaveLength(2)
  attachmentApi.uploadImage
    .mockResolvedValueOnce({ key: 'key/q' })
    .mockResolvedValueOnce({ key: 'key/q2' })
    .mockResolvedValueOnce({ key: 'key/a' })
  syncApi.commands.mockImplementation(async (_operationId, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: 2 })),
  }))
  expect(await syncNow()).toBe(true)
  const record = syncApi.commands.mock.calls[0][1][0].record
  expect(record.images).toEqual(['key/q', 'key/q2'])
  expect(record.answerImages).toEqual(['key/a'])
  expect(await db.outbox.count()).toBe(0)
})

it('云端拉取旧错题后实际刷新路径完成迁移并按当前 revision 入队', async () => {
  syncApi.records.mockResolvedValue({
    records: [
      {
        id: 'old-cloud',
        revision: 4,
        record: {
          id: 'old-cloud',
          type: 'mistake',
          stage: 1,
          mastered: 0,
          nextReviewAt: '2020-01-01',
        },
      },
    ],
  })
  expect(await syncNow()).toBe(true)
  const row = await db.mistakes.get('old-cloud')
  expect(row).toMatchObject({ stage: 4, _rev: 4 })
  expect(typeof row.nextReviewAt).toBe('number')
  expect(useMistakesStore().dueReview.map((x) => x.id)).toEqual(['old-cloud'])
  const pending = await db.outbox.where('recordId').equals('old-cloud').first()
  expect(pending.expectedRevision).toBe(4)
})

it('旧错题迁移入队中断后保留旧格式，重开数据库后恰好入队一次', async () => {
  const legacy = {
    id: 'legacy-interrupted',
    nextReviewAt: '2020-01-01',
    stage: 1,
    mastered: 0,
    _rev: 7,
    history: [{ remembered: false }],
  }
  await db.mistakes.put(legacy)
  const abort = () => {
    throw new Error('outbox interrupted')
  }
  const store = useMistakesStore()
  db.outbox.hook('creating', abort)
  try {
    await expect(store.load()).rejects.toThrow('outbox interrupted')
  } finally {
    db.outbox.hook('creating').unsubscribe(abort)
  }
  db.close()
  await db.open()
  expect(await db.mistakes.get(legacy.id)).toEqual(legacy)
  expect(await db.outbox.count()).toBe(0)
  expect(store.loaded).toBe(false)
  await Promise.all([store.load(), store.load(true)])
  const migrated = await db.mistakes.get(legacy.id)
  expect(migrated).toMatchObject({ ...legacy, stage: 4, nextReviewAt: expect.any(Number) })
  const queued = await db.outbox.toArray()
  expect(queued).toMatchObject([
    { recordId: legacy.id, expectedRevision: 7, record: { stage: 4, history: legacy.history } },
  ])
  await store.load(true)
  expect(await db.outbox.toArray()).toEqual(queued)
})

it('迁移排队期间另一页已删除或更新的错题不会被旧快照覆盖', async () => {
  const old = { stage: 0, mastered: 0, nextReviewAt: '2020-01-01', _rev: 4 }
  await db.mistakes.bulkPut([
    { ...old, id: 'removed' },
    { ...old, id: 'edited' },
  ])
  const edited = { ...old, id: 'edited', stage: 5, nextReviewAt: 12345, _rev: 5 }
  const read = db.mistakes.toArray.bind(db.mistakes)
  const snapshot = vi.spyOn(db.mistakes, 'toArray').mockImplementationOnce(async () => {
    const rows = await read()
    await db.mistakes.delete('removed')
    await db.mistakes.put(edited)
    return rows
  })
  try {
    await useMistakesStore().load(true)
  } finally {
    snapshot.mockRestore()
  }
  expect(await db.mistakes.toArray()).toEqual([edited])
  expect(useMistakesStore().list).toEqual([edited])
  expect(await db.outbox.count()).toBe(0)
})

it('实际错题 store 保存后原子入队，题图和解析图补传完成再同步', async () => {
  const row = await useMistakesStore().add(
    reactive({
      content: '收录按钮回归',
      tags: ['真题'],
      images: [new Blob(['q1']), new Blob(['q2'])],
      answerImages: [new Blob(['a'])],
    }),
  )
  expect(await db.mistakes.count()).toBe(1)
  expect(await db.outbox.count()).toBe(1)
  attachmentApi.uploadImage
    .mockResolvedValueOnce({ key: 'key/q1' })
    .mockResolvedValueOnce({ key: 'key/q2' })
    .mockResolvedValueOnce({ key: 'key/a' })
  syncApi.commands.mockImplementation(async (_op, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: 1 })),
  }))
  expect(await syncNow()).toBe(true)
  expect(await db.mistakes.get(row.id)).toMatchObject({
    tags: ['真题'],
    images: ['key/q1', 'key/q2'],
    answerImages: ['key/a'],
    _rev: 1,
  })
  expect(await db.outbox.count()).toBe(0)
})

it('实际 outbox 写入失败时错题新增也回滚，重试不会重复收录', async () => {
  const fail = () => {
    throw new Error('outbox unavailable')
  }
  db.outbox.hook('creating', fail)
  try {
    await expect(useMistakesStore().add({ content: '原子写入' })).rejects.toThrow(
      'outbox unavailable',
    )
  } finally {
    db.outbox.hook('creating').unsubscribe(fail)
  }
  expect(await db.mistakes.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
  expect(useMistakesStore().list).toHaveLength(0)
  await useMistakesStore().add({ content: '原子写入' })
  expect(await db.mistakes.count()).toBe(1)
  expect(await db.outbox.count()).toBe(1)
})

it('非法旧计时挂起待人工确认，其他任务继续同步且不计入本机时长', async () => {
  const bad = { id: 'invalid-old-session', status: 'done', actualSec: 999999 }
  await db.sessions.put(bad)
  await enqueueRecord('sessions', bad)
  await db.tasks.put({ id: 'healthy-task', title: '正常任务' })
  await enqueueRecord('tasks', { id: 'healthy-task', title: '正常任务' })
  syncApi.commands.mockRejectedValueOnce({
    code: 42201,
    status: 422,
    message: '计时起止时间不合法',
    data: { record_id: bad.id },
  })
  syncApi.commands.mockImplementation(async (_id, changes) => ({
    changed: changes.map((c) => ({ ...c, revision: 1 })),
  }))
  expect(await syncNow()).toBe(true)
  await waitForSync()
  expect(syncState.pendingConflicts.find((c) => c.id === bad.id).invalidSession).toBe(true)
  expect((await db.sessions.get(bad.id)).actualSec).toBe(0)
  expect((await db.sessions.get(bad.id)).validation_issue).toContain('不合法')
  expect((await db.tasks.get('healthy-task'))._rev).toBe(1)
  expect(await db.sessions.count()).toBe(1)
})

function seedDefaults() {
  return DEFAULT_SUBJECTS.map((s, i) => ({
    id: s.id,
    name: s.name,
    color: s.color,
    icon: s.icon,
    tags: [],
    order: i,
    archived: 0,
    builtin: 1,
    createdAt: 1,
  }))
}

it('新设备首登先拉云端科目，不把默认科目当冲突推送', async () => {
  const seeds = seedDefaults()
  await db.subjects.bulkAdd(seeds)
  const server = seeds.map((row, i) => ({
    id: row.id,
    revision: i + 3,
    record: { ...row, type: 'subject' },
  }))
  expect(seeds.map((row) => row.name)).toEqual(['数学', '英语', '政治', '其他'])
  server.push({
    id: 'project',
    revision: 7,
    record: { ...seeds[0], type: 'subject', id: 'project', name: '自定义复试项目' },
  })
  syncApi.records.mockResolvedValue({ records: server })
  await initSyncForUser()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.subjects.count()).toBe(server.length)
  expect((await db.subjects.get('project')).name).toBe('自定义复试项目')
  expect((await db.subjects.get('math'))._rev).toBe(3)
  expect(syncState.pendingConflicts).toHaveLength(0)
  expect(await db.syncMeta.get('bootstrapDone')).toBeTruthy()
})

it('新账号云端为空时默认科目仍会上传，保留AI可用科目目录', async () => {
  const seeds = seedDefaults()
  await db.subjects.bulkAdd(seeds)
  syncApi.records.mockResolvedValue({ records: [] })
  syncApi.commands.mockImplementation(async (_operation, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: 1 })),
  }))
  await initSyncForUser()
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  const sent = syncApi.commands.mock.calls[0][1]
  expect(sent.map((item) => item.id).sort()).toEqual(seeds.map((row) => row.id).sort())
  expect((await db.subjects.get('math'))._rev).toBe(1)
  expect(await db.syncMeta.get('bootstrapDone')).toBeTruthy()
})

it('顺延之前等待201条本地任务按200+1发送，而不把首批成功误作全部确认', async () => {
  const { prepareTaskRollover } = await import('../src/platform/sync/engine')
  await db.syncMeta.put({ key: 'bootstrapDone', value: true })
  await db.outbox.bulkAdd(
    Array.from({ length: 201 }, (_, i) => ({
      recordId: 'T' + i,
      type: 'task',
      expectedRevision: 0,
      version: 1,
      createdAt: i,
      record: { id: 'T' + i, type: 'task', title: 'fixture' },
    })),
  )
  syncApi.commands.mockImplementation(async (_, changes) => ({
    changed: changes.map((c) => ({ ...c, revision: 1 })),
  }))
  await prepareTaskRollover()
  expect(syncApi.commands.mock.calls.map((c) => c[1].length)).toEqual([200, 1])
  expect(await db.outbox.count()).toBe(0)
})

it('40902挂起的任务从outbox移除后仍阻止顺延，重试不擅自覆盖任务', async () => {
  const { prepareTaskRollover } = await import('../src/platform/sync/engine')
  const task = { id: 'conflicted', title: '保留草稿' }
  await db.syncMeta.put({ key: 'bootstrapDone', value: true })
  await db.tasks.put(task)
  await enqueueRecord('tasks', task)
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: { conflicts: [{ id: task.id, revision: 2, record: { ...task, title: '云端' } }] },
  })
  await expect(prepareTaskRollover()).rejects.toThrow('冲突')
  await expect(prepareTaskRollover()).rejects.toThrow('冲突')
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  expect((await db.syncMeta.get('conflict:' + task.id)).value.localRecord.title).toBe('保留草稿')
})

it('同一分科排期冲突后，保留本机时转成独立任务，云端原任务不受影响', async () => {
  const { resolveConflict } = await import('../src/platform/sync/engine')
  const item = {
    id: 'local-week',
    title: '保留我的改动',
    weeklyPractice: true,
    subjectId: 'math',
    scheduledDay: '2026-12-29',
    originalScheduledDay: '2026-12-29',
  }
  await db.tasks.put(item)
  await enqueueRecord('tasks', item)
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: {
      conflicts: [{ id: item.id, record: null, revision: 0, weekly_slot: item.scheduledDay }],
    },
  })
  await syncNow()
  const conflict = syncState.pendingConflicts.find((c) => c.id === item.id)
  expect(conflict?.weeklySlot).toBe(item.scheduledDay)
  expect((await db.syncMeta.get('conflict:' + item.id)).value.weeklySlot).toBe(item.scheduledDay)
  await resolveConflict(item.id, 'local')
  expect((await db.outbox.toArray()).find((i) => i.recordId === item.id).record).toMatchObject({
    id: item.id,
    title: item.title,
    weeklyPractice: false,
    scheduledDay: item.scheduledDay,
  })
  expect((await db.tasks.get(item.id)).weeklyPractice).toBe(false)
})

it('刷新后恢复排期冲突，旧标签不能覆盖已生效的保留云端选择', async () => {
  const { resolveConflict } = await import('../src/platform/sync/engine')
  const item = { id: 'held-week', title: '原本的计划', weeklyPractice: true }
  await db.tasks.put(item)
  const key = 'conflict:' + item.id
  const value = { id: item.id, type: 'task', weeklySlot: '2026-12-29', localRecord: item }
  await db.syncMeta.put({ key, value })
  await initSyncForUser()
  expect(syncState.pendingConflicts.find((c) => c.id === item.id)?.weeklySlot).toBe('2026-12-29')
  await db.syncMeta.delete(key)
  await expect(resolveConflict(item.id, 'local')).rejects.toThrow('计划冲突已变化')
  expect(await db.outbox.count()).toBe(0)
  await db.syncMeta.put({ key, value })
  await resolveConflict(item.id, 'cloud')
  expect(await db.tasks.get(item.id)).toBeUndefined()
  expect(await db.syncMeta.get(key)).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})

it('同批多个离线排期冲突均需立即挂起，不等待下个同步周期', async () => {
  const values = ['first-held', 'second-held'].map((id) => ({
    id,
    title: id,
    weeklyPractice: true,
  }))
  for (const item of values) {
    await db.tasks.put(item)
    await enqueueRecord('tasks', item)
  }
  syncApi.commands.mockRejectedValueOnce({
    code: 40902,
    data: {
      conflicts: values.map(({ id }) => ({
        id,
        record: null,
        revision: 0,
        weekly_slot: '2026-12-29',
      })),
    },
  })
  await syncNow()
  expect(syncState.pendingConflicts.map((c) => c.id)).toEqual(values.map((v) => v.id))
  expect(await db.outbox.count()).toBe(0)
})
