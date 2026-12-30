import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { restoreBackup, inspectBackup } from '../src/utils/restore'
const auth = vi.hoisted(() => ({ isLoggedIn: true, user: null }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('../src/api', () => ({ syncApi: {}, attachmentApi: {} }))
vi.mock('../src/sync/community', () => ({ flushCommunity: vi.fn() }))
const backup = () => ({
  app: 'yanshi',
  version: 4,
  subjects: [],
  sessions: [],
  tasks: [],
  mistakes: [],
})
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await db.open()
})
afterEach(async () => {
  vi.clearAllTimers()
  await db.delete()
  auth.user = null
  await activateAccount(null)
})

it('恢复两类本地图片及云端引用，数据与队列一起提交', async () => {
  const source = backup()
  source.mistakes = [
    {
      id: 'm',
      content: '恢复',
      images: ['data:image/jpeg;base64,cXVlc3Rpb24=', 'mistake/cloud-key'],
      answerImages: ['data:image/png;base64,YW5zd2Vy'],
    },
  ]
  expect(await restoreBackup(source)).toEqual({ imported: 1, skipped: 0 })
  const saved = await db.mistakes.get('m')
  expect(await saved.images[0].text()).toBe('question')
  expect(saved.images[1]).toBe('mistake/cloud-key')
  expect(await saved.answerImages[0].text()).toBe('answer')
  expect(await db.outbox.count()).toBe(1)
})

it('默认跳过同ID，覆盖时使用本机当前revision，不信备份中的版本', async () => {
  await db.tasks.put({ id: 't', title: 'keep', _rev: 5 })
  const source = backup()
  source.tasks = [{ id: 't', title: 'restore', _rev: 99 }]
  expect(await restoreBackup(source)).toEqual({ imported: 0, skipped: 1 })
  expect((await db.tasks.get('t')).title).toBe('keep')
  await restoreBackup(source, { overwrite: true })
  expect(await db.outbox.where('recordId').equals('t').first()).toMatchObject({
    expectedRevision: 5,
    record: { title: 'restore' },
  })
})

it.each([false, true])('合并和覆盖都不允许任务占用本机错题的标识（覆盖 %s）', async (overwrite) => {
  const mistake = { id: 'occupied', content: '保留错题', _rev: 2 }
  await db.mistakes.add(mistake)
  const source = {
    ...backup(),
    subjects: [{ id: 'ok', name: '数学' }],
    tasks: [{ id: mistake.id, title: '新任务' }],
  }
  await expect(restoreBackup(source, { overwrite })).rejects.toThrow('标识')
  expect(await db.mistakes.toArray()).toEqual([mistake])
  expect(await db.subjects.count()).toBe(0)
  expect(await db.tasks.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it.each(['outbox', 'pending', 'conflict'])(
  '本机行已删除时仍保护 %s 中其他类型的记录',
  async (state) => {
    const change = { type: 'task', recordId: 'held', record: null, expectedRevision: 3 }
    if (state === 'outbox') await db.outbox.add(change)
    if (state === 'pending')
      await db.syncMeta.add({ key: 'pendingLearningCommand', value: { items: [change] } })
    if (state === 'conflict')
      await db.syncMeta.add({
        key: 'conflict:held',
        value: { id: 'held', type: 'task', localRecord: null },
      })
    const before = [await db.syncMeta.toArray(), await db.outbox.toArray()]
    const source = { ...backup(), subjects: [{ id: 'held', name: '数学' }] }
    await expect(restoreBackup(source)).rejects.toThrow('标识')
    expect(await db.subjects.count()).toBe(0)
    expect([await db.syncMeta.toArray(), await db.outbox.toArray()]).toEqual(before)
  },
)

it('本机普通缓存不占用学习记录标识，旧任务不能占用待恢复的资料标识', async () => {
  await db.kv.put({ key: 'cache', value: '缓存' })
  await db.tasks.add({ id: 'profile', title: '旧任务' })
  await expect(restoreBackup({ ...backup(), profile: { signature: '本人签名' } })).rejects.toThrow(
    '标识',
  )
  expect(await db.kv.get('profile')).toBeUndefined()
  await restoreBackup({ ...backup(), tasks: [{ id: 'cache', title: '测试' }] })
  expect((await db.tasks.get('cache')).title).toBe('测试')
  expect((await db.kv.get('cache')).value).toBe('缓存')
})

it('冲突中的云端类型也要匹配，不替用户选择本机副本', async () => {
  const held = {
    id: 'shared',
    type: 'task',
    localRecord: null,
    serverRecord: { id: 'shared', type: 'subject', name: '数学' },
  }
  await db.syncMeta.put({ key: 'conflict:shared', value: held })
  const source = { ...backup(), tasks: [{ id: 'shared', title: '备份' }] }
  await expect(restoreBackup(source, { overwrite: true })).rejects.toThrow('标识')
  expect((await db.syncMeta.get('conflict:shared')).value).toEqual(held)
  expect(await db.tasks.count()).toBe(0)
})

it('允许同类型任务按正常合并和覆盖规则恢复，保留原待发版本号', async () => {
  const task = { id: 'existing', title: '本机', _rev: 5 }
  await db.tasks.add(task)
  await db.outbox.add({
    recordId: task.id,
    type: 'task',
    expectedRevision: 5,
    record: { id: task.id, title: task.title, type: 'task' },
  })
  const source = { ...backup(), tasks: [{ id: task.id, title: '备份' }] }
  expect(await restoreBackup(source)).toEqual({ imported: 0, skipped: 1 })
  expect(await restoreBackup(source, { overwrite: true })).toEqual({ imported: 1, skipped: 0 })
  expect(await db.outbox.toArray()).toMatchObject([
    { recordId: task.id, expectedRevision: 5, record: { type: 'task', title: '备份' } },
  ])
})

it('任一表写入失败时，已写入的科目和outbox均回滚', async () => {
  const source = backup()
  source.subjects = [{ id: 'subject', name: '数学' }]
  source.tasks = [{ id: 't', title: 'task' }]
  const fail = () => {
    throw new Error('disk full')
  }
  db.tasks.hook('creating', fail)
  try {
    await expect(restoreBackup(source)).rejects.toThrow('disk full')
  } finally {
    db.tasks.hook('creating').unsubscribe(fail)
  }
  expect(await db.subjects.count()).toBe(0)
  expect(await db.tasks.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it('损坏图片、重复ID、其他账号和敏感字段在导入前拒绝', async () => {
  const source = backup()
  source.mistakes = [{ id: 'm', images: ['data:broken'] }]
  await expect(restoreBackup(source)).rejects.toThrow('图片格式')
  const duplicate = backup()
  duplicate.tasks = [{ id: 't' }, { id: 't' }]
  expect(() => inspectBackup(duplicate)).toThrow('标识')
  expect(() => inspectBackup({ ...backup(), ownerId: 999 })).toThrow('所属账号')
  const sensitive = backup()
  sensitive.tasks = [{ id: 't', token: 'secret' }]
  expect(() => inspectBackup(sensitive)).toThrow('不允许')
  expect(await db.mistakes.count()).toBe(0)
})

it('V5备份恢复个人时间节点并同步，旧备份隐私字段不会覆盖在线隐私开关', async () => {
  const source = {
    ...backup(),
    version: 5,
    timeNodes: [
      {
        id: 'node-one',
        value: {
          node_name: '复试',
          target_date: '2028-03-01',
          show_on_home: true,
          custom_msg: '加油',
        },
      },
    ],
    profile: { nickname: '备份昵称', privacy_mode: false },
  }
  await restoreBackup(source)
  expect(await db.timeNodes.get('node-one')).toMatchObject({ value: { node_name: '复试' } })
  expect(await db.outbox.where('recordId').equals('node-one').first()).toMatchObject({
    type: 'timeNode',
  })
  expect((await db.kv.get('profile')).value).not.toHaveProperty('privacy_mode')
})

it.each([true, false, -1, 1441, 0.25, '', '1e2', '3.5', {}, []])(
  '预览及恢复拒绝无效目标 %j，任务、资料和待发记录均不受影响',
  async (value) => {
    const source = {
      ...backup(),
      tasks: [{ id: 'incoming', title: '备份任务' }],
      profile: { daily_goal_min: value },
    }
    await db.kv.put({ key: 'profile', value: { daily_goal_min: 95 } })
    expect(() => inspectBackup(source)).toThrow('每日专注目标')
    await expect(restoreBackup(source, { overwrite: true })).rejects.toThrow('每日专注目标')
    expect((await db.kv.get('profile')).value.daily_goal_min).toBe(95)
    expect(await db.tasks.count()).toBe(0)
    expect(await db.outbox.count()).toBe(0)
  },
)

it.each([
  [1, 1],
  ['95', 95],
  [1440, 1440],
  [null, null],
])('恢复合法目标 %s，不修改原备份，资料与待发记录保持一致', async (value, expected) => {
  const source = { ...backup(), profile: { daily_goal_min: value } }
  await restoreBackup(source)
  expect(source.profile.daily_goal_min).toBe(value)
  expect((await db.kv.get('profile')).value.daily_goal_min).toBe(expected)
  expect((await db.outbox.toArray())[0].record.value.daily_goal_min).toBe(expected)
})

it('旧休息日只可由同账号原样回传，预览之后更改目标也会重新检查', async () => {
  await activateAccount(823)
  auth.user = { id: 823, daily_goal_min: 0 }
  const source = { ...backup(), ownerId: 823, profile: { daily_goal_min: '0' } }
  expect(inspectBackup(source)).toMatchObject({ tasks: 0 })
  auth.user.daily_goal_min = 120
  await expect(restoreBackup(source)).rejects.toThrow('休息日')
  auth.user = { id: 824, daily_goal_min: 0 }
  expect(() => inspectBackup(source)).toThrow('休息日')
  expect(await db.outbox.count()).toBe(0)
  auth.user = { id: 823, daily_goal_min: '0' }
  await restoreBackup(source)
  expect((await db.kv.get('profile')).value.daily_goal_min).toBe(0)
  expect((await db.outbox.toArray())[0].record.value.daily_goal_min).toBe(0)
})

it.each([
  ['exam_date', '2026-02-30'],
  ['exam_date', '2100-02-29'],
  ['exam_date', '2028-2-29'],
  ['exam_date', '2028-13-01'],
  ['exam_date', true],
  ['nickname', '  甲  '],
  ['nickname', '张'.repeat(41)],
  ['target_school', 'a'.repeat(33)],
  ['signature', {}],
  ['signature', '签'.repeat(81)],
  ['figure_id', 'a'.repeat(25)],
  ['notify_enabled', '2'],
  ['notify_enabled', []],
  ['custom_motto', '好'.repeat(501)],
  ['onboarding_state', 'unknown'],
  ['unknown', 'x'],
])('备份预览及恢复均拒绝非法 %s（%#），不写入同批任务', async (field, invalid) => {
  const source = {
    ...backup(),
    profile: { [field]: invalid },
    tasks: [{ id: 'safe', title: '保留任务' }],
  }
  expect(() => inspectBackup(source)).toThrow('备份中的')
  await expect(restoreBackup(source, { overwrite: true })).rejects.toThrow('备份中的')
  expect(await db.kv.get('profile')).toBeUndefined()
  expect(await db.tasks.get('safe')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})

it('备份接受闰日与多字节字符，规范化通知且不改原文件', async () => {
  const profile = {
    exam_date: ' 2000-02-29 ',
    nickname: '🦊'.repeat(40),
    signature: null,
    notify_enabled: 'OFF',
    onboarding_state: ' done ',
    custom_motto: '字'.repeat(500),
  }
  await restoreBackup({ ...backup(), profile })
  expect((await db.kv.get('profile')).value).toEqual({
    ...profile,
    exam_date: '2000-02-29',
    notify_enabled: false,
    onboarding_state: 'done',
  })
  expect(profile.notify_enabled).toBe('OFF')
})

const timers = { focusMin: '45', shortBreakMin: 5, longBreakMin: 15, longBreakEvery: 4 }
it('学习偏好按预览后的内容入库和待发，旧版未设置的方向和预算仍省略', async () => {
  const settings = { ...timers, bulletText: ' '.repeat(81) + '个人寄语 ' }
  const source = { ...backup(), learningSettings: settings }
  expect(inspectBackup(source).tasks).toBe(0)
  await restoreBackup(source)
  const expected = { ...timers, focusMin: 45, bulletEnabled: true, bulletText: '个人寄语' }
  expect((await db.kv.get('learning-settings')).value).toEqual(expected)
  expect((await db.outbox.toArray())[0].record.value).toEqual(expected)
  expect(settings.bulletText).toHaveLength(86)
  expect(settings.focusMin).toBe('45')
})

it.each([
  false,
  [],
  { ...timers, unknown: true },
  { ...timers, planningBudgetMin: null },
  { ...timers, longBreakEvery: true },
  { ...timers, shortBreakMin: [1] },
  { ...timers, focusMin: '0x19' },
  { ...timers, bulletText: '字'.repeat(81) },
])('无效偏好 %# 不进入本机与出站批次', async (learningSettings) => {
  const source = { ...backup(), learningSettings, tasks: [{ id: 'safe', title: '学习' }] }
  expect(() => inspectBackup(source)).toThrow()
  await expect(restoreBackup(source)).rejects.toThrow()
  expect(await db.tasks.get('safe')).toBeUndefined()
  expect(await db.kv.get('learning-settings')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})

it('预览之后偏好被改变时，在写入事务内重新校验并回滚同批任务', async () => {
  const source = {
    ...backup(),
    learningSettings: { ...timers },
    tasks: [{ id: 'task', title: '任务' }],
  }
  const mutate = () => {
    source.learningSettings.bulletText = '字'.repeat(81)
  }
  db.tasks.hook('creating', mutate)
  try {
    await expect(restoreBackup(source)).rejects.toThrow('寄语最多')
  } finally {
    db.tasks.hook('creating').unsubscribe(mutate)
  }
  expect(await db.tasks.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it.each([
  { dueDate: '2026-02-30' },
  { scheduledDay: '2025-13-01' },
  { originalScheduledDay: '2027-02-29' },
  { dueDate: 1 },
  { title: ' ' },
  { title: 'a'.repeat(201) },
  { estimatedMin: true },
  { estimatedMin: 1441 },
  { subjectId: 's'.repeat(101) },
  { acceptCriteria: 'a'.repeat(501) },
  { dayPeriod: 'night' },
  { done: 2 },
  { id: 'profile' },
  { id: 'learning-settings' },
  { revision: 123 },
])('异常任务 %# 在预览和导入前被拒，保留同批本机记录', async (patch) => {
  const original = { id: 'old', title: '本机任务', _rev: 3 }
  await db.tasks.put(original)
  const source = {
    ...backup(),
    tasks: [
      { id: 'old', title: '替换' },
      { id: 'new', title: '任务', ...patch },
    ],
    profile: { nickname: '正常资料' },
  }
  expect(() => inspectBackup(source)).toThrow('备份')
  await expect(restoreBackup(source, { overwrite: true })).rejects.toThrow('备份')
  expect(await db.tasks.toArray()).toEqual([original])
  expect(await db.kv.get('profile')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})

it.each([
  { target_date: '2026-02-30' },
  { target_date: '' },
  { node_name: '' },
  { custom_msg: '字'.repeat(501) },
  { show_on_home: 'nope' },
  { unknown: true },
])('异常时间节点 %# 不阻塞其他记录入队', async (patch) => {
  const value = { node_name: '模拟考试', target_date: '2032-02-29', ...patch }
  const source = { ...backup(), version: 5, timeNodes: [{ id: 'node', value }] }
  expect(() => inspectBackup(source)).toThrow('备份')
  await expect(restoreBackup(source)).rejects.toThrow()
  expect(await db.timeNodes.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})

it('有效闰日与未排期、无截止日期的旧任务均能恢复', async () => {
  const tasks = [
    { id: 'legacy', title: '旧任务', dueDate: '', done: false },
    {
      id: 'leap',
      title: '闰日',
      scheduledDay: '2028-02-29',
      originalScheduledDay: '',
      estimatedMin: 1440,
    },
  ]
  await restoreBackup({ ...backup(), tasks })
  expect(await db.tasks.count()).toBe(2)
  expect(await db.outbox.count()).toBe(2)
})

it('旧文件中仅有标题、缺少日期的节点不能入队，也不会替它猜测日期', async () => {
  const source = { ...backup(), version: 5, timeNodes: [{ id: 'node', value: { title: '考试' } }] }
  await expect(restoreBackup(source)).rejects.toThrow('节点日期')
  expect(await db.timeNodes.count()).toBe(0)
  expect(await db.outbox.count()).toBe(0)
})
