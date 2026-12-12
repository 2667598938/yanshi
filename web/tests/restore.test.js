import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db } from '../src/db'
import { restoreBackup, inspectBackup } from '../src/utils/restore'
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isLoggedIn: true }) }))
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

it('当前导出的 v5 能在本机按原规则检查，不泄露设备级标识且保留时长标记', async () => {
  const { buildBackup } = await import('../src/utils/backup')
  await db.sessions.put({
    id: 'synthetic-focus',
    actualSec: 0,
    conflict_flag: true,
    conflict_duration_sec: 120,
    deviceId: 'fixture-device',
    focusDay: { version: 1, zone: 'Asia/Shanghai', boundary: '00:00' },
    pauseIntervals: [],
  })
  const file = JSON.parse(JSON.stringify(await buildBackup(db)))
  expect(inspectBackup(file).sessions).toBe(1)
  expect(file.sessions[0]).toMatchObject({
    actualSec: 0,
    conflict_flag: true,
    conflict_duration_sec: 120,
    focusDay: { version: 1, zone: 'Asia/Shanghai', boundary: '00:00' },
    pauseIntervals: [],
  })
  expect(file.sessions[0]).not.toHaveProperty('deviceId')
})
