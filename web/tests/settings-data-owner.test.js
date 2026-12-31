// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { Blob as NativeBlob } from 'node:buffer'
import Dexie from 'dexie'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import { buildBackup } from '../src/utils/backup'
import Settings from '../src/views/SettingsCategoryView.vue'
import { db, activateAccount, currentKey, readCurrentRaw, writeCurrentRaw } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { attachmentApi, syncApi } from '../src/api'
import {
  pauseSyncForAccountSwitch,
  resumeSyncAfterAccountSwitch,
  resetSyncRuntime,
} from '../src/sync/engine'
import { confirmOk, confirmState, confirmCancel } from '../src/composables/useConfirm'
import { useTimerStore } from '../src/stores/timer'
import { useSubjectsStore } from '../src/stores/subjects'
import { useMistakesStore } from '../src/stores/mistakes'
import { useTimeNodesStore } from '../src/stores/timeNodes'

vi.mock('../src/utils/backup', async (original) => ({
  buildBackup: vi.fn((await original()).buildBackup),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ params: { category: 'data' }, query: {} }),
}))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn().mockResolvedValue([]) },
  timerApi: {},
  authApi: {},
  publicApi: { config: vi.fn().mockResolvedValue({ enabled_auth_channels: [] }) },
  attachmentApi: { storage: vi.fn(), reclaim: vi.fn() },
  syncApi: { records: vi.fn(), commands: vi.fn() },
  messageApi: { unread: vi.fn().mockResolvedValue({ count: 0 }) },
}))
vi.mock('../src/sync/engine', async (original) => ({
  ...(await original()),
  pauseSyncForAccountSwitch: vi.fn().mockResolvedValue(),
  resumeSyncAfterAccountSwitch: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn())
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/composables/useNotificationPreference', () => ({
  useNotificationPreference: () => ({ toggle: vi.fn(), busy: false }),
}))

let wrapper, auth
const button = (label) => wrapper.findAll('button').find((b) => b.text().includes(label))
const backup = (id) =>
  JSON.stringify({
    app: 'yanshi',
    version: 4,
    subjects: [],
    sessions: [],
    mistakes: [],
    tasks: [{ id, title: id }],
  })
function pending() {
  let release
  const promise = new Promise((resolve) => {
    release = resolve
  })
  return { promise, release }
}
async function selectFile(text) {
  const input = wrapper.get('input[type=file]')
  Object.defineProperty(input.element, 'files', { configurable: true, value: [{ size: 1, text }] })
  await input.trigger('change')
  await flushPromises()
}
async function switchToB() {
  auth.setUser({ id: 32, nickname: '乙' })
  await activateAccount(32)
  auth.$patch({ accessToken: 'synthetic-b', awaitingLocalAccount: false })
  await db.tasks.put({ id: 'stay', title: '乙的任务', _rev: 5 })
  await db.kv.put({ key: 'profile', value: { nickname: '乙' } })
  await flushPromises()
}
beforeEach(async () => {
  await activateAccount(31)
  auth = useAuthStore()
  auth.setUser({ id: 31, nickname: '甲' })
  auth.$patch({ accessToken: 'synthetic', awaitingLocalAccount: false })
  vi.spyOn(auth, 'fetchMe').mockResolvedValue()
  await db.tasks.add({ id: 'a', title: '甲的任务', _rev: 3 })
  wrapper = mount(Settings, {
    global: { stubs: { RouterLink: true, ProfileCard: true, BlobImage: true } },
  })
  await flushPromises()
  await vi.waitFor(() => expect(auth.user.nickname).toBe('甲'))
})
afterEach(async () => {
  wrapper.unmount()
  resetSyncRuntime()
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})

it.each([
  [undefined, '有错题图片已失效，请在错题本中替换或移除后再同步'],
  [true, '本机已保留待补传的错题原图，将自动重试'],
])('立即同步区分自动补传和手动修正，保留待发原文 %s', async (retryImages, message) => {
  const item = {
    type: 'mistake',
    recordId: 'm',
    expectedRevision: 0,
    record: { id: 'm', type: 'mistake', images: ['gone'] },
    createdAt: 1,
    imageIssue: true,
    retryImages,
  }
  await db.outbox.add(item)
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  syncApi.records.mockResolvedValue({ records: [] })
  await button('立即同步').trigger('click')
  await vi.waitFor(() => expect(toast).toHaveBeenCalledWith(message))
  expect(syncApi.commands).not.toHaveBeenCalled()
  expect(await db.outbox.toArray()).toMatchObject([item])
})

it('清除日期只对勾选的任务版本生效，不影响其他任务或必填节点，也不提前写入本机', async () => {
  const tasks = ['first', 'second'].map((id) => ({ id, title: id, dueDate: 'bad' }))
  const node = { id: 'node', value: { node_name: '考试', target_date: 'bad' } }
  await db.tasks.bulkAdd(tasks)
  await db.timeNodes.add(node)
  await db.outbox.bulkAdd(
    [...tasks, node].map((record) => {
      const type = record === node ? 'timeNode' : 'task'
      return {
        recordId: record.id,
        type,
        record: { ...record, type },
        expectedRevision: 0,
        version: record.id,
        dateIssue: [record === node ? 'target_date' : 'dueDate'],
      }
    }),
  )
  const forms = () => wrapper.findAll('[aria-label="修正待同步日期"] form')
  await vi.waitFor(() => expect(forms()).toHaveLength(3))
  const [first, second, exam] = forms()
  await first.get('input[type=checkbox]').setValue(true)
  expect(first.get('input[type=date]').element.disabled).toBe(true)
  expect(second.get('input[type=date]').element.required).toBe(true)
  expect(second.get('input[type=checkbox]').element.checked).toBe(false)
  expect(exam.find('input[type=checkbox]').exists()).toBe(false)
  expect(exam.get('input[type=date]').element.required).toBe(true)
  await second.trigger('submit')
  expect(wrapper.text()).toContain('请逐项修正日期')
  expect(await db.tasks.bulkGet(['first', 'second'])).toEqual(tasks)
  await db.outbox.where('recordId').equals('first').modify({ version: 'new-version' })
  await vi.waitFor(() => expect(forms()[0].get('input[type=checkbox]').element.checked).toBe(false))
  expect(forms()[0].get('input[type=date]').element.required).toBe(true)
})

it.each(['本机', '待绑定'])('%s图片打包期间换号不得下载混合备份', async (source) => {
  const downloads = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  let finish
  vi.stubGlobal(
    'FileReader',
    class {
      readAsDataURL() {
        finish = () => {
          this.result = 'data:image/png;base64,YQ=='
          this.onload()
        }
      }
    },
  )
  const image = new NativeBlob(['a'], { type: 'image/png' })
  await db.mistakes.add({ id: 'm', images: [source === '本机' ? image : 'pending'] })
  if (source === '待绑定') {
    await db.syncMeta.put({ key: 'mistakeUpload:m', value: [{ image: 'pending', blob: image }] })
  }
  await button('导出个人学习备份').trigger('click')
  await vi.waitFor(() => expect(finish).toBeTypeOf('function'))
  await switchToB()
  finish()
  const payload = await buildBackup.mock.results[0].value
  await flushPromises()
  expect([payload.ownerId, payload.tasks[0].title, payload.profile?.nickname]).toEqual([
    '31',
    '甲的任务',
    undefined,
  ])
  expect(downloads).not.toHaveBeenCalled()
})

it('导出只使用当前账号资料，不夹带其他窗口写入的共享偏好', async () => {
  const downloads = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  localStorage.setItem(
    'yanshi:app',
    JSON.stringify({ nickname: '别的窗口', dreamSchool: '旧学校' }),
  )
  await button('导出个人学习备份').trigger('click')
  await vi.waitFor(() => expect(downloads).toHaveBeenCalledOnce())
  const payload = JSON.parse(await downloads.mock.calls[0][0].text())
  expect(payload).toMatchObject({
    ownerId: '31',
    tasks: [{ title: '甲的任务' }],
    settings: { nickname: '甲' },
  })
  expect(JSON.stringify(payload)).not.toContain('旧学校')
})

it('备份文件读取期间换号不能显示旧预览', async () => {
  const read = pending()
  await selectFile(() => read.promise)
  await switchToB()
  read.release(backup('A'))
  await flushPromises()
  expect(button('合并恢复')).toBeUndefined()
})

it('预览时拒绝跨表标识冲突，预览后另一窗口新写入的错题也能阻止导入', async () => {
  await db.mistakes.put({ id: 'existing', content: '原有错题' })
  await selectFile(async () => backup('existing'))
  await vi.waitFor(() => expect(toast).toHaveBeenCalledWith(expect.stringContaining('标识')))
  expect(button('合并恢复')).toBeUndefined()
  toast.mockClear()
  await selectFile(async () => backup('late'))
  await vi.waitFor(() => expect(button('合并恢复')).toBeDefined())
  await db.mistakes.put({ id: 'late', content: '另一窗口新写入' })
  await button('合并恢复').trigger('click')
  await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalledOnce())
  expect(toast).toHaveBeenCalledWith(expect.stringContaining('标识'))
  expect(await db.tasks.get('late')).toBeUndefined()
  expect((await db.mistakes.get('late')).content).toBe('另一窗口新写入')
  expect(await db.outbox.count()).toBe(0)
})

it('两次选文件乱序读取时仅恢复最后选择的版本和时间节点', async () => {
  const read = pending()
  await selectFile(() => read.promise)
  await selectFile(async () =>
    JSON.stringify({
      ...JSON.parse(backup('latest')),
      version: 5,
      ownerId: '31',
      timeNodes: [{ id: 'node', value: { node_name: '考试', target_date: '2032-02-29' } }],
    }),
  )
  read.release(backup('old'))
  await vi.waitFor(() => expect(button('合并恢复')).toBeDefined())
  await button('合并恢复').trigger('click')
  await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalledOnce())
  expect(await db.tasks.get('old')).toBeUndefined()
  expect(await db.tasks.get('latest')).toMatchObject({ title: 'latest' })
  expect(await db.timeNodes.get('node')).toMatchObject({
    value: { node_name: '考试', target_date: '2032-02-29' },
  })
  expect(await db.outbox.count()).toBe(2)
  expect(toast).toHaveBeenCalledWith('已恢复2条，跳过0条重复记录')
})

it.each(['restore', 'clear'])('写入 %s 事务中会话失效则回滚任务和待发队列', async (action) => {
  const expire = () => {
    auth.sessionGeneration++
  }
  db.outbox.hook('creating', expire)
  try {
    if (action === 'restore') {
      await selectFile(async () => backup('imported'))
      await vi.waitFor(() => expect(button('合并恢复')).toBeDefined())
      await button('合并恢复').trigger('click')
    } else {
      await button('清空本地记录').trigger('click')
      await wrapper.get('.sheet input[type=checkbox]').setValue(true)
      await button('确认清空').trigger('click')
    }
    await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalledOnce())
    expect(auth.sessionGeneration).toBe(2)
    expect(await db.tasks.toArray()).toEqual([{ id: 'a', title: '甲的任务', _rev: 3 }])
    expect(await db.outbox.count()).toBe(0)
    expect(wrapper.find('.sheet').exists()).toBe(false)
  } finally {
    db.outbox.hook('creating').unsubscribe(expire)
  }
})

it.each(['restore', 'clear'])('等待同步时换号不会在新库执行 %s', async (action) => {
  const wait = pending()
  pauseSyncForAccountSwitch.mockReturnValueOnce(wait.promise)
  if (action === 'restore') {
    await selectFile(async () => backup('A'))
    await vi.waitFor(() => expect(button('合并恢复')).toBeDefined())
    await button('合并恢复').trigger('click')
  } else {
    await button('清空本地记录').trigger('click')
    await wrapper.get('.sheet input[type=checkbox]').setValue(true)
    await button('确认清空').trigger('click')
  }
  expect(pauseSyncForAccountSwitch).toHaveBeenCalledOnce()
  await switchToB()
  wait.release()
  await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalledOnce())
  expect(await db.tasks.toArray()).toEqual([{ id: 'stay', title: '乙的任务', _rev: 5 }])
  expect(await db.outbox.count()).toBe(0)
  expect(wrapper.find('.sheet').exists()).toBe(false)
})

it('清缓存期间重复点击或改选删除云端不扩大原操作范围', async () => {
  const wait = pending()
  pauseSyncForAccountSwitch.mockReturnValueOnce(wait.promise)
  await db.tasks.add({ id: 'local', title: '未同步' })
  await button('清空本地记录').trigger('click')
  const submit = button('确认清空')
  await submit.trigger('click')
  await wrapper.get('.sheet input[type=checkbox]').setValue(true)
  await submit.trigger('click')
  wait.release()
  await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalled())
  expect(await db.tasks.toArray()).toEqual([{ id: 'local', title: '未同步' }])
  expect(await db.outbox.count()).toBe(0)
  expect(pauseSyncForAccountSwitch).toHaveBeenCalledOnce()
})

it('删除记录时保留另一窗口刚开启的计时，按原版本发送墓碑', async () => {
  const wait = pending()
  pauseSyncForAccountSwitch.mockReturnValueOnce(wait.promise)
  const timer = useTimerStore()
  timer.current = { id: 'old' }
  writeCurrentRaw(currentKey(), JSON.stringify(timer.current))
  await button('清空本地记录').trigger('click')
  await wrapper.get('.sheet input[type=checkbox]').setValue(true)
  await button('确认清空').trigger('click')
  writeCurrentRaw(currentKey(), JSON.stringify({ id: 'new' }))
  wait.release()
  await vi.waitFor(() => expect(resumeSyncAfterAccountSwitch).toHaveBeenCalledOnce())
  expect(JSON.parse(readCurrentRaw(currentKey()))).toEqual({ id: 'new' })
  expect(await db.outbox.toArray()).toMatchObject([
    { recordId: 'a', expectedRevision: 3, record: null },
  ])
})

async function addLocalVersions() {
  await db.tasks.add({ id: 'dup', title: '原任务' })
  await db.outbox.bulkAdd(
    ['原任务', '另一份待核对任务'].map((title, i) => ({
      recordId: 'dup',
      type: 'task',
      record: { id: 'dup', title, type: 'task' },
      opId: '',
      expectedRevision: 0,
      createdAt: i,
    })),
  )
  await vi.waitFor(() => expect(button('保留版本 2')).toBeDefined())
  await button('保留版本 2').trigger('click')
  expect(confirmState.visible).toBe(true)
}

async function showOfflineCopies(type) {
  const id = 'same-name'
  const table = type === 'subject' ? 'subjects' : 'timeNodes'
  const records =
    type === 'subject'
      ? [
          { id, name: '数学', color: '#aaa', archived: 0 },
          { id, name: '数学', color: '#456', archived: 1, tags: ['极限', '求导'] },
        ]
      : ['2028-02-29', '2028-03-01'].map((target_date, i) => ({
          id,
          value: {
            node_name: '初试',
            target_date,
            show_on_home: !i,
            custom_msg: i ? '沉着应考' : '加油',
          },
        }))
  await db[table].put(records[0])
  await db.outbox.bulkAdd(
    records.map((record, i) => ({
      type,
      recordId: id,
      record: { ...record, type },
      expectedRevision: 0,
      version: 'offline-' + i,
      createdAt: i,
    })),
  )
  await vi.waitFor(() => expect(button('保留版本 2')).toBeDefined())
  await button('保留版本 2').trigger('click')
  return { id, table, records }
}

it.each(['subject', 'timeNode'])('同名 %s 显示版本差异，确认后更新对应列表', async (type) => {
  const { id, table, records } = await showOfflineCopies(type)
  const subject = type === 'subject'
  const store = subject ? useSubjectsStore() : useTimeNodesStore()
  const copy = wrapper.get('[aria-label="本机版本核对"]').text()
  for (const text of subject
    ? ['科目 · 数学', '使用中', '已归档', '颜色 · #456', '标签 · 极限、求导']
    : ['个人时间节点 · 初试', '2028-02-29', '2028-03-01', '首页显示 · 否', '沉着应考'])
    expect(copy).toContain(text)
  expect(confirmState.message).toContain('保留版本 2')
  expect(confirmState.message).toContain(subject ? '数学 · 已归档' : '初试 · 2028-03-01')
  expect(confirmState.message).toContain('其他本机版本将被丢弃')
  expect(await db[table].get(id)).toEqual(records[0])
  confirmOk()
  await vi.waitFor(() => expect(store.list.find((row) => row.id === id)).toEqual(records[1]))
  expect(await db[table].get(id)).toEqual(records[1])
  expect(await db.outbox.toArray()).toMatchObject([{ type, record: { ...records[1], type } }])
  // 列表先由 store 更新，版本按钮由独立的 Dexie liveQuery 订阅移除。
  await vi.waitFor(() => expect(button('保留版本 2')).toBeUndefined())
})

it('核对时间节点时换号会撤回确认，另一账号不能看到寄语或选定原账号版本', async () => {
  const { id, records } = await showOfflineCopies('timeNode')
  await switchToB()
  expect(confirmState.visible).toBe(false)
  confirmOk()
  await flushPromises()
  expect(wrapper.text()).not.toContain('沉着应考')
  expect(await db.timeNodes.get(id)).toBeUndefined()
  await activateAccount(31)
  expect(await db.timeNodes.get(id)).toEqual(records[0])
  expect(await db.outbox.count()).toBe(2)
})

it('另一窗口修改科目的归档状态时撤回确认，保留两份科目', async () => {
  const { id, records } = await showOfflineCopies('subject')
  const other = (await db.outbox.toArray())[1]
  await db.outbox.update(other.id, { 'record.archived': 0 })
  await vi.waitFor(() => expect(confirmState.visible).toBe(false))
  confirmOk()
  await flushPromises()
  expect(await db.subjects.get(id)).toEqual(records[0])
  expect(await db.outbox.count()).toBe(2)
})

it('核对本机任务时取消选择保留原文和副本', async () => {
  await addLocalVersions()
  expect(confirmState.message).toContain('另一份待核对任务')
  confirmCancel()
  await flushPromises()
  expect(await db.outbox.count()).toBe(2)
  expect((await db.tasks.get('dup')).title).toBe('原任务')
})

it('核对本机任务时换号，旧确认立即取消且不带入其他账号', async () => {
  await addLocalVersions()
  await switchToB()
  expect(confirmState.visible).toBe(false)
  confirmOk()
  await flushPromises()
  expect(wrapper.text()).not.toContain('另一份待核对任务')
  expect(await db.outbox.count()).toBe(0)
  expect(await db.tasks.get('dup')).toBeUndefined()
  await activateAccount(31)
  expect(await db.outbox.count()).toBe(2)
})

it('另一窗口改动本机版本时取消旧确认并展示新内容', async () => {
  await addLocalVersions()
  const other = (await db.outbox.toArray())[1]
  await db.outbox.update(other.id, { record: { ...other.record, title: '窗口的新内容' } })
  await vi.waitFor(() => expect(confirmState.visible).toBe(false))
  expect(wrapper.text()).toContain('窗口的新内容')
  expect(await db.outbox.count()).toBe(2)
})

it.each(['confirm', 'switch'])('同题不同解析展示全部复习记录，核对期间 %s', async (action) => {
  const id = 'math-copy'
  const original = { id, content: '求极限', analysis: '先代入', stage: 0, mastered: 0, history: [] }
  const other = {
    ...original,
    analysis: '等价替换',
    reason: 'method',
    idea: '比较阶数',
    stage: 1,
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
      version: 'v' + i,
      createdAt: i,
    })),
  )
  await vi.waitFor(() => expect(button('保留版本 2')).toBeDefined())
  const text = wrapper.get('[aria-label="本机版本核对"]').text()
  for (const field of [
    '错题 · 求极限',
    '先代入',
    '等价替换',
    '思路/方法',
    '比较阶数',
    '记住了',
    '5 分钟',
    '北京时间',
  ])
    expect(text).toContain(field)
  await button('保留版本 2').trigger('click')
  expect(confirmState.message).toContain('求极限')
  if (action === 'switch') {
    await switchToB()
    expect(confirmState.visible).toBe(false)
    confirmOk()
    await flushPromises()
    expect(wrapper.text()).not.toContain('求极限')
    expect(await db.mistakes.count()).toBe(0)
    await activateAccount(31)
    expect(await db.outbox.count()).toBe(2)
    expect(await db.mistakes.get(id)).toEqual(original)
    return
  }
  confirmOk()
  await vi.waitFor(() =>
    expect(useMistakesStore().list.find((row) => row.id === id)).toEqual(other),
  )
  expect(await db.outbox.toArray()).toMatchObject([{ record: { ...other, type: 'mistake' } }])
})

function storageWith(...keys) {
  return {
    used_bytes: 2048,
    quota_bytes: 4096,
    grace_hours: 24,
    orphan_count: keys.length,
    orphan_bytes: keys.length * 512,
    candidates: keys.map((key) => ({ key, size: 512 })),
  }
}
async function showStorage(...keys) {
  attachmentApi.storage.mockResolvedValue(storageWith(...keys))
  await button('图片空间与回收').trigger('click')
  await vi.waitFor(() => expect(button('张未引用图片')).toBeDefined())
}
it.each(['switch', 'relogin', 'close'])('图片回收的确认失效后不继续执行 %s', async (action) => {
  await showStorage('mistake/31/a.jpg')
  await button('张未引用图片').trigger('click')
  expect(confirmState.visible).toBe(true)
  if (action === 'switch') await switchToB()
  if (action === 'relogin') auth.sessionGeneration++
  if (action === 'close') await wrapper.get('.sheet .btn-ghost').trigger('click')
  const expired = !confirmState.visible
  confirmOk()
  await flushPromises()
  expect(attachmentApi.reclaim).not.toHaveBeenCalled()
  expect(expired).toBe(true)
})

it('确认成功和发请求之间重登，原确认不能继续回收', async () => {
  await showStorage('mistake/31/a.jpg')
  await button('张未引用图片').trigger('click')
  confirmOk()
  auth.sessionGeneration++
  await flushPromises()
  expect(attachmentApi.reclaim).not.toHaveBeenCalled()
})

it('关闭重开后旧的图片用量不能覆盖新清单', async () => {
  const read = pending()
  attachmentApi.storage.mockReturnValueOnce(read.promise)
  await button('图片空间与回收').trigger('click')
  await wrapper.get('.sheet .btn-ghost').trigger('click')
  await showStorage('new-1', 'new-2')
  read.release(storageWith('old'))
  await flushPromises()
  expect(button('回收 2 张未引用图片')).toBeDefined()
})

it('图片回收排除本机记录、离线副本、待确认命令、冲突和 AI 草稿，确认时重新核对', async () => {
  const keys = ['local', 'offline', 'inflight', 'held', 'draft', 'new', 'free'].map(
    (x) => 'mistake/31/' + x + '.jpg',
  )
  await db.mistakes.put({ id: 'm', images: [keys[0]] })
  await db.outbox.add({ type: 'mistake', recordId: 'm', record: { answerImages: [keys[1]] } })
  await db.syncMeta.put({
    key: 'pendingLearningCommand',
    value: { items: [{ record: { images: [keys[2]] } }] },
  })
  await db.syncMeta.put({ key: 'conflict:m', value: { localRecord: { images: [keys[3]] } } })
  await db.kv.put({ key: 'ai:draft:7', value: { images: [{ key: keys[4] }] } })
  await showStorage(...keys)
  expect(button('回收 2 张未引用图片')).toBeDefined()
  await button('张未引用图片').trigger('click')
  await db.kv.put({ key: 'ai:draft', value: { images: [keys[5]] } })
  attachmentApi.reclaim.mockResolvedValue({ deleted: 1, freed_bytes: 512, failed: 0 })
  confirmOk()
  await vi.waitFor(() => expect(attachmentApi.reclaim).toHaveBeenCalledWith([keys[6]]))
})

it('旧服务端未提供确认清单时不执行全量回收，可重新读取后分批确认', async () => {
  attachmentApi.storage.mockResolvedValueOnce({ orphan_count: 501 })
  await button('图片空间与回收').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('暂时无法核对图片清单')
  expect(button('张未引用图片')).toBeUndefined()
  const keys = Array.from({ length: 501 }, (_, i) => 'key' + i)
  attachmentApi.storage.mockResolvedValueOnce(storageWith(...keys))
  await button('重新读取').trigger('click')
  await vi.waitFor(() => expect(button('回收 500 张未引用图片')).toBeDefined())
  expect(wrapper.text()).toContain('另外 1 张需分批核对')
  await button('张未引用图片').trigger('click')
  confirmCancel()
  await flushPromises()
  expect(attachmentApi.reclaim).not.toHaveBeenCalled()
})

it('回收响应迟到时不刷新新账号的空间或显示旧结果', async () => {
  const response = pending()
  attachmentApi.reclaim.mockReturnValueOnce(response.promise)
  await showStorage('old')
  await button('张未引用图片').trigger('click')
  confirmOk()
  await vi.waitFor(() => expect(attachmentApi.reclaim).toHaveBeenCalledOnce())
  await switchToB()
  await showStorage('new-a', 'new-b')
  toast.mockClear()
  response.release({ deleted: 1, freed_bytes: 512, failed: 0 })
  await flushPromises()
  expect(attachmentApi.storage).toHaveBeenCalledTimes(2)
  expect(button('回收 2 张未引用图片').element.disabled).toBe(false)
  expect(toast).not.toHaveBeenCalled()
})

it('旧版待发图片只有键时提示备份可能不完整', async () => {
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  await db.mistakes.add({ id: 'm', answerImages: ['missing'] })
  await db.outbox.add({ recordId: 'm', type: 'mistake', imageIssue: true })
  await button('导出个人学习备份').trigger('click')
  await vi.waitFor(() =>
    expect(toast).toHaveBeenCalledWith(expect.stringContaining('图片可能不完整')),
  )
})

it('打包后超出恢复上限时仍允许保存原件，并提示无法直接恢复', async () => {
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  const download = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  vi.spyOn(Blob.prototype, 'size', 'get').mockReturnValue(100 * 1024 * 1024 + 1)
  await button('导出个人学习备份').trigger('click')
  await vi.waitFor(() => expect(download).toHaveBeenCalledOnce())
  expect(toast).toHaveBeenCalledWith(expect.stringContaining('无法直接恢复'))
})
