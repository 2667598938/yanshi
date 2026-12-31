import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { db, activateAccount, localAccountScope } from '../src/db'
import { syncApi, attachmentApi } from '../src/api'
import {
  enqueueRecord,
  writeRecord,
  inspectRejectedProfile,
  inspectRejectedPreferences,
  inspectRejectedDates,
  repairRejectedDates,
  repairRejectedPreferences,
  repairRejectedProfile,
  initSyncForUser,
  syncNow,
  resetSyncRuntime,
  syncState,
  waitForSync,
} from '../src/sync/engine'
import { useMistakesStore } from '../src/stores/mistakes'
import { useLearningSettingsStore, DEFAULT_LEARNING_SETTINGS } from '../src/stores/learningSettings'
import { DEFAULT_SUBJECTS } from '../src/data/subjects'

vi.mock('../src/api', () => ({
  syncApi: { commands: vi.fn(), records: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true, accessToken: 'synthetic', user: { id: 31 } }),
}))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await activateAccount(31)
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
  syncApi.records.mockResolvedValue({ records: server })
  await initSyncForUser()
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.subjects.count()).toBe(8)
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

it('已转换却漏入队的旧错题按相同云端 revision 补传，不回退增量游标', async () => {
  const remote = {
    id: 'legacy-missed',
    type: 'mistake',
    nextReviewAt: '2020-01-01',
    stage: 1,
    mastered: 0,
    history: [{ remembered: false }],
  }
  const { type, ...fields } = remote
  const local = {
    ...fields,
    nextReviewAt: new Date('2020-01-01T00:00:00').getTime(),
    stage: 4,
    _rev: 7,
  }
  await db.mistakes.put(local)
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.syncMeta.put({ key: 'pullCursor', value: 91 })
  syncApi.records.mockImplementation(async (query) =>
    query
      ? { records: [], cursor: 91 }
      : { records: [{ id: local.id, record: remote, revision: 7 }], cursor: 91 },
  )
  syncApi.commands.mockImplementation(async (_op, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: 8 })),
  }))
  expect(await syncNow()).toBe(true)
  expect(syncApi.records).toHaveBeenCalledWith()
  expect(syncApi.records).toHaveBeenCalledWith({ since: 91 })
  expect(syncApi.commands).toHaveBeenCalledOnce()
  expect(syncApi.commands.mock.calls[0][1]).toEqual([
    {
      id: local.id,
      expectedRevision: 7,
      record: { ...fields, type, stage: 4, nextReviewAt: local.nextReviewAt },
    },
  ])
  expect(await db.mistakes.get(local.id)).toEqual({ ...local, _rev: 8 })
  expect(await db.outbox.count()).toBe(0)
  db.close()
  await db.open()
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands).toHaveBeenCalledOnce()
  expect((await db.syncMeta.get('pullCursor')).value).toBe(91)
})

it('不推断本地改动、不同 revision、云端删除或已确认的新格式错题', async () => {
  const base = {
    type: 'mistake',
    nextReviewAt: '2020-01-01',
    stage: 1,
    mastered: 0,
    content: '旧内容',
  }
  const local = {
    nextReviewAt: new Date('2020-01-01T00:00:00').getTime(),
    stage: 4,
    mastered: 0,
    content: '旧内容',
    _rev: 7,
  }
  const fixtures = [
    {
      id: 'different-content',
      record: { ...base, id: 'different-content' },
      revision: 7,
      local: { ...local, content: '用户的其他改动' },
    },
    { id: 'different-revision', record: { ...base, id: 'different-revision' }, revision: 8, local },
    { id: 'deleted', record: null, revision: 8, local },
    {
      id: 'already-current',
      record: { ...base, id: 'already-current', nextReviewAt: local.nextReviewAt, stage: 4 },
      revision: 7,
      local,
    },
  ]
  await db.mistakes.bulkPut(fixtures.map((item) => ({ ...item.local, id: item.id })))
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  await db.syncMeta.put({ key: 'pullCursor', value: 91 })
  syncApi.records.mockImplementation(async (query) =>
    query
      ? { records: [], cursor: 91 }
      : {
          records: fixtures.map(({ id, record, revision }) => ({ id, record, revision })),
          cursor: 91,
        },
  )
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.outbox.count()).toBe(0)
})

it('题图补传期间整条错题被删除，旧响应不能让它重新入队或从云端复活', async () => {
  const store = useMistakesStore()
  const item = await store.add({
    content: '待删除错题',
    images: [new Blob(['old'])],
    answerImages: [],
  })
  syncApi.commands.mockImplementation(async (_op, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: 1 })),
  }))
  attachmentApi.uploadImage.mockImplementationOnce(async () => {
    await store.remove(item.id)
    return { key: 'key/old' }
  })
  expect(await syncNow()).toBe(true)
  expect(await db.mistakes.get(item.id)).toBeUndefined()
  expect(await db.outbox.where('recordId').equals(item.id).count()).toBe(0)
  expect(
    syncApi.commands.mock.calls
      .flatMap(([, changes]) => changes)
      .some((x) => x.id === item.id && x.record),
  ).toBe(false)
})

it.each(['images', 'answerImages'])(
  '%s 补传期间换成同大小图片并编辑内容，旧响应不覆盖新版本',
  async (field) => {
    const store = useMistakesStore()
    const item = await store.add({ content: '原题', [field]: [new Blob(['old'])] })
    attachmentApi.uploadImage
      .mockImplementationOnce(async () => {
        await store.update(item.id, { content: '替换题', [field]: [new Blob(['new'])] })
        return { key: 'key/old' }
      })
      .mockResolvedValueOnce({ key: 'key/new' })
    syncApi.commands.mockImplementation(async (_op, changes) => ({
      changed: changes.map((change) => ({ ...change, revision: 1 })),
    }))
    expect(await syncNow()).toBe(true)
    const saved = await db.mistakes.get(item.id)
    expect(saved.content).toBe('替换题')
    expect(await saved[field][0].text()).toBe('new')
    expect(await db.outbox.where('recordId').equals(item.id).count()).toBe(1)
    expect(await syncNow()).toBe(true)
    expect(await db.mistakes.get(item.id)).toMatchObject({
      content: '替换题',
      [field]: ['key/new'],
      _rev: 1,
    })
    const sent = syncApi.commands.mock.calls
      .flatMap(([, changes]) => changes)
      .filter((x) => x.id === item.id)
    expect(sent).toHaveLength(1)
    expect(sent[0].record[field]).toEqual(['key/new'])
  },
)

it('旧窗口复习时保留其他窗口写入的题文、附件和历史，视图与待同步内容一致', async () => {
  const store = useMistakesStore()
  const item = await store.add({ content: '原题' })
  await store.update(item.id, { nextReviewAt: Date.now() - 1 })
  const previous = {
    date: '2026-12-01',
    remembered: false,
    at: 1,
    fromStage: 0,
    intervalMinutes: 5,
  }
  await db.mistakes.update(item.id, {
    content: '修正题文',
    images: ['key/updated'],
    history: [previous],
    _rev: 8,
  })
  expect(await store.review(item.id, true)).toEqual({ advanced: true })
  // Only the live record was changed by this fixture. The original queued
  // version has not been acknowledged, so it must survive the review too.
  const changes = await db.outbox.where('recordId').equals(item.id).toArray()
  expect(changes).toHaveLength(2)
  expect(changes[0]).toMatchObject({
    expectedRevision: 0,
    record: { content: '原题', history: [] },
  })
  const queued = changes[1]
  expect(queued.expectedRevision).toBe(8)
  for (const row of [
    await db.mistakes.get(item.id),
    store.list.find((m) => m.id === item.id),
    queued.record,
  ]) {
    expect(row).toMatchObject({ content: '修正题文', images: ['key/updated'], stage: 1 })
    expect(row.history).toHaveLength(2)
    expect(row.history[0]).toEqual(previous)
  }
})

it('T18 重连后先原样确认断网前的批次，随即推送后续复习，无需等下一次定时轮询', async () => {
  const store = useMistakesStore()
  const row = await store.add({ content: '断网后的复习' })
  syncApi.commands.mockRejectedValueOnce(new Error('offline'))
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  expect(await syncNow()).toBe(false)
  const first = syncApi.commands.mock.calls[0]
  await store.update(row.id, { nextReviewAt: Date.now() - 1 })
  expect((await store.review(row.id, true)).advanced).toBe(true)
  syncApi.commands.mockImplementation(async (_id, changes) => ({
    changed: changes.map((change) => ({ ...change, revision: change.expectedRevision + 1 })),
  }))
  expect(await syncNow()).toBe(true)
  await waitForSync()
  expect(syncApi.commands.mock.calls[1]).toEqual(first)
  expect(syncApi.commands).toHaveBeenCalledTimes(3)
  const [op, changes] = syncApi.commands.mock.calls[2]
  expect(op).not.toBe(first[0])
  expect(changes[0]).toMatchObject({
    id: row.id,
    expectedRevision: 1,
    record: { stage: 1, history: [{ remembered: true }] },
  })
  expect(await db.outbox.count()).toBe(0)
})

it('同一毫秒替换等长题图，旧窗口不能删除新图', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  const store = useMistakesStore()
  const item = await store.add({ content: '图题', images: [new Blob(['old'])] })
  const shown = store.list[0]
  await store.update(item.id, { images: [new Blob(['new'])] })
  const pending = await db.outbox.toArray()
  expect(await store.remove(item.id, shown)).toBe('changed')
  const [image] = (await db.mistakes.get(item.id)).images
  expect(await image.text()).toBe('new')
  expect(await db.outbox.toArray()).toEqual(pending)
})

const badProfile = {
  key: 'profile',
  id: 'profile',
  syncType: 'profile',
  _rev: 7,
  value: { nickname: '保留昵称', exam_date: '2026-02-30' },
}
const rejection = {
  status: 400,
  code: 40004,
  message: '个人设置内容无效',
  data: { record_id: 'profile', record_type: 'profile', fields: ['exam_date'] },
}
const acceptChanges = async (operationId, changes) => ({
  operationId,
  changed: changes.map((c) => ({ ...c, revision: c.expectedRevision + 1 })),
})

it.each([rejection.data, null])(
  '历史资料积压经明确拒绝后只隔离原版本，重启后可修正并补发 %#',
  async (data) => {
    await writeRecord('kv', badProfile)
    await writeRecord('tasks', { id: 'ok', title: '正常任务' })
    syncApi.commands
      .mockRejectedValueOnce(new Error('网络中断'))
      .mockRejectedValueOnce({ ...rejection, data })
      .mockImplementation(acceptChanges)
    expect(await syncNow()).toBe(false)
    const pending = (await db.syncMeta.get('pendingLearningCommand')).value
    expect(pending.items).toHaveLength(2)
    resetSyncRuntime()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
    const [operation, changes] = syncApi.commands.mock.calls[2]
    expect(operation).not.toBe(pending.operationId)
    expect(changes.map((change) => change.id)).toEqual(['ok'])
    expect((await db.tasks.get('ok'))._rev).toBe(1)
    expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
    expect(await db.syncMeta.get('lastSyncAt')).toBeUndefined()
    const row = await inspectRejectedProfile(db)
    expect(row.profileIssue).toEqual(['exam_date'])
    expect(row.record.value).toEqual(badProfile.value)
    resetSyncRuntime()
    syncApi.records.mockResolvedValue({
      records: [
        {
          id: 'profile',
          revision: 8,
          record: {
            id: 'profile',
            type: 'profile',
            key: 'profile',
            value: { nickname: '云端昵称' },
          },
        },
      ],
    })
    expect(await syncNow()).toBe(false)
    expect(await db.kv.get('profile')).toEqual(badProfile)
    expect(syncApi.commands).toHaveBeenCalledTimes(3)
    const scope = localAccountScope()
    await expect(repairRejectedProfile(scope, row, { exam_date: '2027-02-29' })).rejects.toThrow(
      '考试日期',
    )
    await expect(repairRejectedProfile(scope, row, { nickname: '不应变更' })).rejects.toThrow(
      '逐项',
    )
    expect(await db.kv.get('profile')).toEqual(badProfile)
    await repairRejectedProfile(scope, row, { exam_date: '2028-02-29' })
    expect(await inspectRejectedProfile(db)).toBeUndefined()
    expect(await syncNow()).toBe(true)
    expect(syncApi.commands.mock.calls[3][1][0]).toMatchObject({
      expectedRevision: 7,
      record: { value: { nickname: '保留昵称', exam_date: '2028-02-29' } },
    })
    expect(await db.outbox.count()).toBe(0)
  },
)

it.each([
  { ...rejection, status: 503 },
  { ...rejection, data: { ...rejection.data, record_id: 'another' } },
  { ...rejection, data: { ...rejection.data, fields: ['unknown'] } },
  { ...rejection, message: '任务字段无效', data: null },
])('不明确的资料拒绝不改变原批次 %#', async (error) => {
  await writeRecord('kv', badProfile)
  syncApi.commands.mockRejectedValue(error)
  expect(await syncNow()).toBe(false)
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
  expect(await inspectRejectedProfile(db)).toBeUndefined()
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeDefined()
})

it('晚到的拒绝不隔离已更正资料或覆盖新版本', async () => {
  await writeRecord('kv', badProfile)
  const next = { ...badProfile, value: { ...badProfile.value, exam_date: '2030-12-01' } }
  syncApi.commands
    .mockImplementationOnce(async () => {
      await writeRecord('kv', next)
      throw rejection
    })
    .mockImplementation(acceptChanges)
  await syncNow()
  await waitForSync()
  expect((await db.kv.get('profile')).value).toEqual(next.value)
  expect(syncApi.commands.mock.calls[1][1][0].record.value).toEqual(next.value)
  expect(await db.outbox.count()).toBe(0)
})

it('同账号其他窗口修改昵称后不重发坏日期，过期表单、重复副本和换号均不得覆盖', async () => {
  await writeRecord('kv', badProfile)
  syncApi.commands.mockRejectedValue(rejection)
  await syncNow()
  const scope = localAccountScope()
  const original = await inspectRejectedProfile(db)
  const next = { ...badProfile, value: { ...badProfile.value, nickname: '新昵称' } }
  await writeRecord('kv', next)
  await syncNow()
  expect(syncApi.commands).toHaveBeenCalledTimes(1)
  const patch = { exam_date: '2030-12-01' }
  await expect(repairRejectedProfile(scope, original, patch)).rejects.toThrow('已变化')
  const current = await inspectRejectedProfile(db)
  const duplicate = await db.outbox.add({ ...current, id: undefined, version: 'other' })
  expect(await inspectRejectedProfile(db)).toBeUndefined()
  await expect(repairRejectedProfile(scope, current, patch)).rejects.toThrow('已变化')
  await db.outbox.delete(duplicate)
  await activateAccount(32)
  await expect(repairRejectedProfile(scope, current, patch)).rejects.toThrow('切换')
  expect(await db.kv.get('profile')).toBeUndefined()
  await db.delete()
  await activateAccount(31)
  expect(await db.kv.get('profile')).toEqual(next)
})

it('服务端拒绝过期休息日和其他字段时保留全部原值，可一次修正多项', async () => {
  const value = { daily_goal_min: 0, notify_enabled: 'nope', target_school: 'own-school' }
  await writeRecord('kv', { ...badProfile, value })
  const fields = ['daily_goal_min', 'notify_enabled']
  syncApi.commands
    .mockRejectedValueOnce({ ...rejection, data: { ...rejection.data, fields } })
    .mockImplementation(acceptChanges)
  expect(await syncNow()).toBe(false)
  const row = await inspectRejectedProfile(db)
  expect(row.record.value).toEqual(value)
  expect(row.profileIssue).toEqual(fields)
  const scope = localAccountScope()
  await expect(
    repairRejectedProfile(scope, row, { daily_goal_min: '0', notify_enabled: false }),
  ).rejects.toThrow('每日专注目标')
  await repairRejectedProfile(scope, row, { daily_goal_min: '115', notify_enabled: false })
  expect(await syncNow()).toBe(true)
  expect((await db.kv.get('profile')).value).toEqual({
    daily_goal_min: 115,
    notify_enabled: false,
    target_school: 'own-school',
  })
  expect(await db.outbox.count()).toBe(0)
})

const preferencesError = {
  ...rejection,
  data: { record_id: 'learning-settings', record_type: 'preferences', fields: ['bulletText'] },
}
const oldPreferences = {
  key: 'learning-settings',
  id: 'learning-settings',
  syncType: 'preferences',
  _rev: 3,
  value: { focusMin: 45, bulletText: ' '.repeat(81) + '保留寄语', majorTrack: 'cs408' },
}

it.each([true, false])(
  '同批个人资料与偏好被依次拒绝，不影响任务且可分别核对修正 %#',
  async (firstProfile) => {
    await writeRecord('kv', oldPreferences)
    await writeRecord('kv', badProfile)
    await writeRecord('tasks', { id: 'ok', title: '仍需同步' })
    const errors = firstProfile ? [rejection, preferencesError] : [preferencesError, rejection]
    syncApi.commands
      .mockRejectedValueOnce(errors[0])
      .mockRejectedValueOnce(errors[1])
      .mockImplementation(acceptChanges)
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands.mock.calls.map(([, changes]) => changes.length)).toEqual([3, 2, 1])
    expect((await db.tasks.get('ok'))._rev).toBe(1)
    expect(await db.outbox.count()).toBe(2)
    const prefs = await inspectRejectedPreferences(db)
    expect(prefs.record.value).toEqual(oldPreferences.value)
    await expect(useLearningSettingsStore().save({ focusMin: 50 })).rejects.toThrow('核对')
    resetSyncRuntime()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).toHaveBeenCalledTimes(3)
    const scope = localAccountScope()
    await repairRejectedPreferences(scope, prefs)
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands.mock.calls[3][1][0]).toMatchObject({
      id: 'learning-settings',
      expectedRevision: 3,
    })
    expect((await db.kv.get('learning-settings')).value).toEqual({
      ...oldPreferences.value,
      bulletText: '保留寄语',
    })
    expect(await inspectRejectedPreferences(db)).toBeUndefined()
    const profile = await inspectRejectedProfile(db)
    expect(profile.record.value).toEqual(badProfile.value)
    await repairRejectedProfile(scope, profile, { exam_date: '2030-01-01' })
    expect(await syncNow()).toBe(true)
    expect(await db.outbox.count()).toBe(0)
  },
)

it('过期偏好确认不能覆盖其他窗口写入的后续版本', async () => {
  await writeRecord('kv', oldPreferences)
  syncApi.commands.mockRejectedValueOnce(preferencesError).mockImplementation(acceptChanges)
  await syncNow()
  const row = await inspectRejectedPreferences(db)
  const next = { ...oldPreferences, value: { bulletText: '当前寄语', planningBudgetMin: 120 } }
  await writeRecord('kv', next)
  await expect(repairRejectedPreferences(localAccountScope(), row)).rejects.toThrow('已变化')
  expect(await syncNow()).toBe(true)
  expect((await db.kv.get(next.id)).value).toEqual(next.value)
})

it.each([
  [
    'tasks',
    'task',
    { title: '保留任务', dueDate: '2026-02-30', originalScheduledDay: 'bad' },
    ['dueDate', 'originalScheduledDay'],
  ],
  [
    'timeNodes',
    'timeNode',
    { value: { node_name: '保留节点', target_date: 'bad' } },
    ['target_date'],
  ],
])(
  '旧版 %s 日期异常仅在收到明确拒绝后挂起，修正保留原版本与其他内容',
  async (table, type, raw, fields) => {
    const record = { id: 'dated', _rev: 4, ...raw }
    const rejected = {
      status: 400,
      code: 40004,
      data: { record_id: record.id, record_type: type, fields },
    }
    await writeRecord(table, record)
    await writeRecord('tasks', { id: 'ok', title: '当天计划' })
    syncApi.commands.mockRejectedValueOnce(rejected).mockImplementation(acceptChanges)
    expect(await syncNow()).toBe(false)
    expect((await db.tasks.get('ok'))._rev).toBe(1)
    const [row] = await inspectRejectedDates(db)
    expect(row.dateIssue).toEqual(fields)
    resetSyncRuntime()
    expect(await syncNow()).toBe(false)
    expect(syncApi.commands).toHaveBeenCalledTimes(2)
    const patch = Object.fromEntries(fields.map((key) => [key, '2032-02-29']))
    const scope = localAccountScope()
    await expect(
      repairRejectedDates(scope, row, { ...patch, [fields[0]]: '2031-02-29' }),
    ).rejects.toThrow('有效日期')
    await expect(repairRejectedDates(scope, row, { ...patch, id: 'other' })).rejects.toThrow('逐项')
    if (type === 'timeNode')
      await expect(repairRejectedDates(scope, row, { target_date: '' })).rejects.toThrow()
    expect(await db[table].get(record.id)).toEqual(record)
    await repairRejectedDates(scope, row, patch)
    await expect(repairRejectedDates(scope, row, patch)).rejects.toThrow('已变化')
    expect(await syncNow()).toBe(true)
    const updated = type === 'task' ? { ...raw, ...patch } : { value: { ...raw.value, ...patch } }
    expect(await db[table].get(record.id)).toMatchObject({ ...updated, _rev: 5 })
    expect(await db.outbox.count()).toBe(0)
  },
)

it('任务的三个日期可明确清空，缺项、非字符串或空白输入不能替代清除确认', async () => {
  const record = {
    id: 'legacy-dates',
    title: '保留任务',
    _rev: 7,
    dueDate: '2026-02-30',
    scheduledDay: 'bad',
    originalScheduledDay: '2026-13-01',
  }
  const clear = { dueDate: '', scheduledDay: '', originalScheduledDay: '' }
  await writeRecord('tasks', record)
  syncApi.commands
    .mockRejectedValueOnce({
      status: 400,
      code: 40004,
      data: { record_id: record.id, record_type: 'task', fields: Object.keys(clear) },
    })
    .mockImplementation(acceptChanges)
  expect(await syncNow()).toBe(false)
  const [row] = await inspectRejectedDates(db)
  const scope = localAccountScope()
  for (const patch of [{ dueDate: '' }, { ...clear, dueDate: null }, { ...clear, dueDate: ' ' }])
    await expect(repairRejectedDates(scope, row, patch)).rejects.toThrow()
  expect(await db.tasks.get(record.id)).toEqual(record)
  expect(await inspectRejectedDates(db)).toEqual([row])
  await repairRejectedDates(scope, row, clear)
  await expect(repairRejectedDates(scope, row, clear)).rejects.toThrow('已变化')
  expect(await syncNow()).toBe(true)
  expect(syncApi.commands.mock.calls.at(-1)[1]).toMatchObject([
    { id: record.id, expectedRevision: 7, record: clear },
  ])
  expect(await db.tasks.get(record.id)).toMatchObject({ ...record, ...clear, _rev: 8 })
  expect(await db.outbox.count()).toBe(0)
})

it('字段与本机不符的日期错误保留原操作号', async () => {
  await writeRecord('tasks', { id: 'bad', title: '测试', dueDate: '2026-02-30' })
  syncApi.commands.mockRejectedValue({
    status: 400,
    code: 40004,
    data: { record_id: 'bad', record_type: 'task', fields: ['scheduledDay'] },
  })
  expect(await syncNow()).toBe(false)
  expect(await inspectRejectedDates(db)).toEqual([])
  expect(await syncNow()).toBe(false)
  expect(syncApi.commands.mock.calls[1]).toEqual(syncApi.commands.mock.calls[0])
})
