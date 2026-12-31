import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useTimeNodesStore } from '../src/stores/timeNodes'
import { resetSyncRuntime } from '../src/sync/engine'
import { timeNodeApi } from '../src/api'

vi.mock('../src/api', () => ({ timeNodeApi: { list: vi.fn() } }))

const local = (id, _rev = 1) => ({
  id,
  _rev,
  value: { node_name: id + _rev, target_date: '2027-01-01' },
})
const remote = (id, _rev) => ({ id, _rev, ...local(id, _rev).value })

beforeEach(async () => {
  await activateAccount(354)
  useAuthStore().user = { id: 354 }
  useAuthStore().accessToken = 'synthetic'
})

afterEach(async () => {
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

async function delayList() {
  const { promise, resolve } = Promise.withResolvers()
  const started = Promise.withResolvers()
  timeNodeApi.list.mockImplementationOnce(() => {
    started.resolve()
    return promise
  })
  const loading = useTimeNodesStore().load(true)
  await started.promise
  return (rows) => {
    resolve(rows)
    return loading
  }
}

it('旧列表不能删除其他窗口已同步的新节点、回退新版或复活刚删除的节点', async () => {
  await db.timeNodes.bulkPut([local('edited'), local('removed'), local('obsolete')])
  const finish = await delayList()
  await db.timeNodes.bulkPut([local('added'), local('edited', 3)])
  await db.timeNodes.delete('removed')
  await finish([remote('edited', 2), remote('removed', 1), remote('incoming', 1)])
  const expected = [local('added'), local('edited', 3), local('incoming')]
  expect(await db.timeNodes.toArray()).toEqual(expected)
  expect(useTimeNodesStore().list).toEqual(expected)
})

it('同号重登后旧响应不能写入复用的数据库或覆盖新页面', async () => {
  await db.timeNodes.put(local('current'))
  const finish = await delayList()
  useAuthStore().sessionGeneration++
  const nodes = useTimeNodesStore()
  nodes.$reset()
  await finish([remote('stale', 2)])
  expect(await db.timeNodes.toArray()).toEqual([local('current')])
  expect(nodes.list).toEqual([])
  expect(nodes.loaded).toBe(false)
})

it('重叠强制刷新以最新请求为准，即使先发的响应包含独有记录', async () => {
  const finish = await delayList()
  timeNodeApi.list.mockResolvedValueOnce([remote('latest', 1)])
  await useTimeNodesStore().load(true)
  await finish([remote('stale', 1)])
  expect(await db.timeNodes.toArray()).toEqual([local('latest')])
  expect(useTimeNodesStore().list).toEqual([local('latest')])
})

it('未首次入队、待发、在途和冲突记录保留，已确认版本不能被低版本回退', async () => {
  const expected = [
    local('conflict'),
    local('draft', 0),
    local('flight'),
    local('newer', 4),
    local('queued'),
  ]
  await db.timeNodes.bulkPut(expected)
  await db.outbox.add({ recordId: 'queued', type: 'timeNode' })
  await db.syncMeta.bulkPut([
    { key: 'conflict:conflict', value: { id: 'conflict' } },
    { key: 'pendingLearningCommand', value: { items: [{ recordId: 'flight', type: 'timeNode' }] } },
  ])
  timeNodeApi.list.mockResolvedValueOnce([remote('newer', 3), remote('flight', 2)])
  await useTimeNodesStore().load(true)
  expect(await db.timeNodes.toArray()).toEqual(expected)
})

it('正常合并更高版本并删除云端不再存在的已同步节点', async () => {
  await db.timeNodes.bulkPut([local('old'), local('updated')])
  timeNodeApi.list.mockResolvedValueOnce([remote('updated', 2)])
  await useTimeNodesStore().load(true)
  expect(useTimeNodesStore().list).toEqual([local('updated', 2)])
  expect(await db.timeNodes.toArray()).toEqual([local('updated', 2)])
})

it('不完整的列表不能用作云端删除凭据', async () => {
  await db.timeNodes.put(local('old'))
  timeNodeApi.list.mockResolvedValueOnce([{ id: 'invalid' }])
  await useTimeNodesStore().load(true)
  expect(await db.timeNodes.toArray()).toEqual([local('old')])
})

it('时间节点列表不能在同步拉取前引入与本机科目同编号的节点', async () => {
  const subject = { id: 'occupied', name: '高数', _rev: 1 }
  timeNodeApi.list.mockResolvedValueOnce([remote('occupied', 2), remote('free', 1)])
  await db.subjects.put(subject)
  await useTimeNodesStore().load(true)
  expect(await db.subjects.get(subject.id)).toEqual(subject)
  expect(await db.timeNodes.toArray()).toEqual([local('free')])
})

it.each([
  ['空字符串', ''],
  ['空白节点名', [{ ...remote('old', 2), node_name: '  ' }]],
  ['过长节点名', [{ ...remote('old', 2), node_name: '测'.repeat(81) }]],
  ['损坏的首页标记', [{ ...remote('old', 2), show_on_home: 'false' }]],
  ['过长寄语', [{ ...remote('old', 2), custom_msg: '测'.repeat(501) }]],
  ['未识别的节点字段', [{ ...remote('old', 2), unexpected: 1 }]],
  ['无效日期', [{ ...remote('old', 2), target_date: '2027-02-29' }]],
  ['缺少节点名', [{ id: 'old', _rev: 2, target_date: '2027-01-01' }]],
  ['缺少目标日期', [remote('new', 1), { id: 'old', _rev: 2, node_name: '初试' }]],
])('%s不能覆盖本地节点或删除列表中未返回的节点', async (_, rows) => {
  const original = [local('keep'), local('old')]
  await db.timeNodes.bulkPut(original)
  timeNodeApi.list.mockResolvedValueOnce(rows)
  await useTimeNodesStore().load(true)
  expect(await db.timeNodes.toArray()).toEqual(original)
  expect(useTimeNodesStore().list).toEqual(original)
})

it('有效空数组仍可清除已同步的节点', async () => {
  await db.timeNodes.put(local('old'))
  timeNodeApi.list.mockResolvedValueOnce([])
  await useTimeNodesStore().load(true)
  expect(await db.timeNodes.toArray()).toEqual([])
})

it('本机库与账号不一致时不把上个账号的节点显示在新页面', async () => {
  await db.timeNodes.put(local('old'))
  useAuthStore().user = { id: 355 }
  const nodes = useTimeNodesStore()
  await nodes.load(true)
  expect(nodes.list).toEqual([])
  expect(nodes.loaded).toBe(false)
})

it.each(['save', 'remove'])('账号尚未激活时不执行节点 %s', async (action) => {
  await db.timeNodes.put(local('old'))
  useAuthStore().awaitingLocalAccount = true
  await expect(useTimeNodesStore()[action]('old', local('new').value)).rejects.toThrow('账号')
  expect(await db.timeNodes.toArray()).toEqual([local('old')])
  expect(await db.outbox.count()).toBe(0)
})

it.each(['save', 'remove'])('节点 %s 入队期间同号重登，原件和队列一起回滚', async (action) => {
  const nodes = useTimeNodesStore()
  const auth = useAuthStore()
  await db.timeNodes.put(local('old'))
  const changeSession = () => {
    auth.sessionGeneration++
  }
  db.outbox.hook('creating', changeSession)
  try {
    await expect(nodes[action]('old', local('new').value)).rejects.toThrow('账号')
  } finally {
    db.outbox.hook('creating').unsubscribe(changeSession)
  }
  expect(await db.timeNodes.toArray()).toEqual([local('old')])
  expect(await db.outbox.count()).toBe(0)
  expect(nodes.list).toEqual([])
  await nodes[action]('old', local('new').value)
  const saved = action === 'save' ? [{ ...local('old'), value: local('new').value }] : []
  expect(nodes.list).toEqual(saved)
  expect(await db.timeNodes.toArray()).toEqual(saved)
  expect(await db.outbox.toArray()).toMatchObject([
    {
      recordId: 'old',
      type: 'timeNode',
      expectedRevision: 1,
      record: action === 'save' ? { value: local('new').value } : null,
    },
  ])
})

it('本机列表初始化时只读本机，激活完成后才允许云端刷新', async () => {
  await db.timeNodes.put(local('offline'))
  const auth = useAuthStore()
  auth.awaitingLocalAccount = true
  await useTimeNodesStore().load(true)
  expect(timeNodeApi.list).not.toHaveBeenCalled()
  expect(useTimeNodesStore().list).toEqual([local('offline')])
  auth.awaitingLocalAccount = false
  timeNodeApi.list.mockResolvedValueOnce([])
  await useTimeNodesStore().load(true)
  expect(useTimeNodesStore().list).toEqual([])
})
