// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import GroupLearningView from '../src/features/rooms/pages/GroupLearningView.vue'
import SchoolBullets from '../src/features/schools/components/SchoolBullets.vue'
import { groupApi, inspirationApi } from '../src/api'
const state = vi.hoisted(() => ({ auth: null, settings: null }))
vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => state.auth }))
vi.mock('../src/features/study/stores/learningSettings', () => ({
  useLearningSettingsStore: () => state.settings,
}))
vi.mock('../src/api', () => ({
  roomApi: { list: vi.fn().mockResolvedValue([]) },
  groupApi: { members: vi.fn(), learning: vi.fn(), changes: vi.fn() },
  inspirationApi: { bullets: vi.fn() },
}))
let wrapper
beforeEach(() => {
  vi.useFakeTimers()
  vi.clearAllMocks()
  state.auth = reactive({ user: { id: 1 } })
  state.settings = reactive({
    value: { bulletEnabled: true, focusMin: 25 },
    load: vi.fn().mockResolvedValue(),
    save: vi.fn(async (value) => {
      Object.assign(state.settings.value, value)
    }),
  })
  groupApi.members.mockResolvedValue([{ id: 2, nickname: '组员', is_private_mode: false }])
  groupApi.learning.mockResolvedValue({
    items: [{ id: 'task', type: 'task', title: '原任务' }],
    cursor: 4,
    next: null,
  })
  groupApi.changes.mockResolvedValue({ items: [], cursor: 4, has_more: false })
  inspirationApi.bullets.mockResolvedValue([{ id: 1, content: '管理员的寄语' }])
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
})
async function openGroup() {
  wrapper = mount(GroupLearningView, { global: { stubs: { RouterLink: true, BlobImage: true } } })
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('组员'))
    .trigger('click')
  await flushPromises()
}
it('首次快照后只请求增量，删除不残留，隐私切换立即清空', async () => {
  await openGroup()
  expect(wrapper.text()).toContain('原任务')
  groupApi.changes.mockResolvedValue({
    items: [
      { id: 'task', record: null },
      { id: 'new', record: { id: 'new', type: 'task', title: '新任务' } },
    ],
    cursor: 7,
    has_more: false,
  })
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(groupApi.learning).toHaveBeenCalledTimes(1)
  expect(groupApi.changes).toHaveBeenLastCalledWith(2, 4, null)
  expect(wrapper.text()).toContain('新任务')
  expect(wrapper.text()).not.toContain('原任务')
  groupApi.members.mockResolvedValue([{ id: 2, nickname: '组员', is_private_mode: true }])
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(wrapper.text()).not.toContain('新任务')
  expect(wrapper.text()).toContain('隐私中')
  groupApi.members.mockResolvedValue([{ id: 2, nickname: '组员', is_private_mode: false }])
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(groupApi.learning).toHaveBeenCalledTimes(2)
})
it('分页期间保留首页游标并补拉变更，含空的私人变更页', async () => {
  groupApi.learning
    .mockResolvedValueOnce({
      items: [{ id: 'task', type: 'task', title: '原任务' }],
      next: 'task',
      cursor: 10,
    })
    .mockResolvedValueOnce({ items: [], next: null, cursor: 15 })
  groupApi.changes
    .mockResolvedValueOnce({ items: [], cursor: 210, has_more: true })
    .mockResolvedValueOnce({ items: [{ id: 'task', record: null }], cursor: 211, has_more: false })
  await openGroup()
  expect(groupApi.changes.mock.calls).toEqual([
    [2, 10, null],
    [2, 210, null],
  ])
  expect(wrapper.text()).not.toContain('原任务')
})
it('换账号后在途共享响应不能回填旧数据', async () => {
  let resolve
  groupApi.learning.mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r
      }),
  )
  await openGroup()
  state.auth.user = { id: 3 }
  await flushPromises()
  resolve({ items: [{ id: 'old', type: 'task', title: '旧账号秘密' }], next: null, cursor: 1 })
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧账号秘密')
  expect(groupApi.changes).not.toHaveBeenCalled()
})
it('弹幕只读文案，关闭持久化到个人设置，切账号清掉旧文案', async () => {
  wrapper = mount(SchoolBullets)
  await flushPromises()
  expect(wrapper.text()).toContain('管理员的寄语')
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(state.settings.save).toHaveBeenCalledWith({ bulletEnabled: false })
  expect(state.settings.value.focusMin).toBe(25)
  expect(wrapper.find('.bullet-window').exists()).toBe(false)
  inspirationApi.bullets.mockResolvedValue([])
  state.auth.user = { id: 2 }
  state.settings.value.bulletEnabled = true
  await flushPromises()
  expect(wrapper.text()).not.toContain('管理员的寄语')
  expect(wrapper.find('.bullet').exists()).toBe(true)
})
it('减少动态偏好下文案静态显示', async () => {
  const original = window.matchMedia
  window.matchMedia = () => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  })
  wrapper = mount(SchoolBullets)
  await flushPromises()
  expect(wrapper.get('.bullet').classes()).toContain('still')
  await vi.advanceTimersByTimeAsync(14000)
  expect(wrapper.get('.bullet').text()).toBe('管理员的寄语')
  window.matchMedia = original
})

it('另一设备撤回授权后，即使增量为空也清掉旧明细并重新取快照', async () => {
  groupApi.learning.mockResolvedValueOnce({
    items: [{ id: 't', type: 'task', title: '待撤回' }],
    cursor: 4,
    next: null,
    scope: 'first',
  })
  groupApi.changes.mockResolvedValueOnce({ items: [], cursor: 4, has_more: false, scope: 'first' })
  await openGroup()
  expect(wrapper.text()).toContain('待撤回')
  groupApi.learning.mockResolvedValue({ items: [], cursor: 4, next: null, scope: 'second' })
  groupApi.changes.mockResolvedValue({ items: [], cursor: 4, has_more: false, scope: 'second' })
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(wrapper.text()).not.toContain('待撤回')
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(groupApi.learning).toHaveBeenCalledTimes(2)
})

it('切房后丢弃旧房迟到的增量和后续分页', async () => {
  const { roomApi } = await import('../src/api')
  roomApi.list.mockResolvedValueOnce([{ id: 8, name: '第二间', joined: true }])
  await openGroup()
  let release
  groupApi.changes.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        release = resolve
      }),
  )
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  await wrapper.get('select').setValue('8')
  await flushPromises()
  expect(groupApi.members).toHaveBeenLastCalledWith(8)
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('组员'))
    .trigger('click')
  await flushPromises()
  expect(groupApi.changes).toHaveBeenLastCalledWith(2, 4, 8)
  release({
    items: [{ id: 'task', record: { id: 'task', type: 'task', title: '旧房增量' } }],
    cursor: 55,
    has_more: true,
  })
  await flushPromises()
  expect(groupApi.changes).toHaveBeenCalledTimes(3)
  expect(wrapper.text()).not.toContain('旧房增量')
  expect(wrapper.text()).toContain('原任务')
})

it('最后一页增量送达前撤权，旧授权的新增记录不进入页面', async () => {
  groupApi.learning.mockResolvedValueOnce({
    items: [{ id: 'old', type: 'task', title: '已显示任务' }],
    cursor: 4,
    next: null,
    scope: 'allowed',
  })
  groupApi.changes.mockResolvedValueOnce({ items: [], cursor: 4, scope: 'allowed' })
  await openGroup()
  let release
  groupApi.changes.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        release = resolve
      }),
  )
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  groupApi.changes.mockResolvedValue({ items: [], cursor: 0, scope: 'revoked' })
  release({
    items: [{ id: 'new', record: { id: 'new', type: 'task', title: '迟到的敏感增量' } }],
    cursor: 5,
    scope: 'allowed',
    has_more: false,
  })
  await flushPromises()
  expect(wrapper.text()).not.toContain('迟到的敏感增量')
  expect(wrapper.text()).not.toContain('已显示任务')
  expect(groupApi.changes).toHaveBeenLastCalledWith(2, 5, null)
})

it('复核权限不消费检查期间到达的新游标', async () => {
  groupApi.learning.mockResolvedValueOnce({ items: [], cursor: 1, scope: 'ok' })
  const page = (cursor, title) => ({
    items: [{ id: 'task', record: { id: 'task', type: 'task', title } }],
    cursor,
    scope: 'ok',
    has_more: false,
  })
  groupApi.changes
    .mockResolvedValueOnce(page(2, '第一条'))
    .mockResolvedValueOnce(page(3, '第二条'))
    .mockResolvedValueOnce(page(3, '第二条'))
    .mockResolvedValueOnce({ cursor: 3, scope: 'ok', items: [] })
  await openGroup()
  expect(wrapper.text()).toContain('第一条')
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(groupApi.changes.mock.calls.map((call) => call[1])).toEqual([1, 2, 2, 3])
  expect(wrapper.text()).toContain('第二条')
})

it('断网立即清空并停止轮询，重连只用新快照，丢弃离线前迟到响应', async () => {
  await openGroup()
  expect(wrapper.text()).toContain('原任务')
  let late
  groupApi.changes.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        late = resolve
      }),
  )
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  window.dispatchEvent(new Event('offline'))
  await flushPromises()
  expect(wrapper.text()).not.toContain('原任务')
  expect(wrapper.text()).not.toContain('组员')
  const requests = groupApi.members.mock.calls.length
  await vi.advanceTimersByTimeAsync(10000)
  expect(groupApi.members).toHaveBeenCalledTimes(requests)
  groupApi.learning.mockResolvedValue({ items: [], cursor: 0, scope: 'revoked', next: null })
  groupApi.changes.mockResolvedValue({ items: [], cursor: 0, scope: 'revoked', has_more: false })
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(groupApi.learning).toHaveBeenCalledTimes(2)
  late({
    items: [{ id: 'old', record: { id: 'old', type: 'task', title: '撤权前数据' } }],
    cursor: 7,
    has_more: false,
  })
  await flushPromises()
  expect(wrapper.text()).not.toContain('撤权前数据')
  expect(wrapper.text()).not.toContain('原任务')
})
