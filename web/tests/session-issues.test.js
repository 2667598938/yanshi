// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { activateAccount, db } from '../src/db'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import SessionIssues from '../src/components/SessionIssues.vue'
import { timerApi, syncApi } from '../src/api'
import { useAuthStore } from '../src/stores/auth'
import { waitForSync } from '../src/sync/engine'
vi.mock('../src/stores/auth', async () => {
  const { reactive } = await import('vue')
  const auth = reactive({
    isLoggedIn: true,
    accessToken: 'synthetic',
    user: { id: 8 },
    sessionGeneration: 1,
  })
  return { useAuthStore: () => auth }
})
vi.mock('../src/api', () => ({
  timerApi: { conflicts: vi.fn(), resolve: vi.fn() },
  syncApi: { commands: vi.fn() },
}))
const askConfirm = vi.hoisted(() => vi.fn())
vi.mock('../src/composables/useConfirm', () => ({ askConfirm }))
vi.mock('../src/sync/engine', () => ({
  waitForSync: vi.fn().mockResolvedValue(),
  syncNow: vi.fn().mockResolvedValue(),
}))
beforeEach(async () => {
  useAuthStore().user = { id: 8 }
  await activateAccount(8)
})
afterEach(async () => {
  await db.delete()
})
const items = [
  { id: 'a', revision: 2, started_at: 1000, ended_at: 3000, seconds: 1200 },
  { id: 'b', revision: 1, started_at: 2000, ended_at: 4000, seconds: 1200 },
  { id: 'c', revision: 3, started_at: 3500, ended_at: 5500, seconds: 1200 },
]
it.each(['switch', 'relogin', 'unmount', 'waiting'])(
  '无效计时确认不跨会话、卸载或同步等待删除同名记录（%s）',
  async (action) => {
    const auth = useAuthStore()
    timerApi.conflicts.mockResolvedValue({ groups: [], invalid: [{ id: 'shared', revision: 2 }] })
    const wrapper = mount(SessionIssues)
    await flushPromises()
    let release
    const pending = new Promise((resolve) => {
      release = resolve
    })
    if (action === 'waiting') {
      askConfirm.mockResolvedValueOnce(true)
      waitForSync.mockReturnValueOnce(pending)
    } else askConfirm.mockReturnValueOnce(pending)
    await wrapper.get('.btn-outline').trigger('click')
    await flushPromises()
    if (action === 'switch') auth.user = { id: 9 }
    else if (action === 'unmount') wrapper.unmount()
    else auth.sessionGeneration++
    await flushPromises()
    release(true)
    await flushPromises()
    if (action !== 'unmount') wrapper.unmount()
    expect(syncApi.commands).not.toHaveBeenCalled()
  },
)

it('有效确认只发送原记录的墓碑，在途轮询不能替换确认对象', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let answer, refresh
  timerApi.conflicts
    .mockResolvedValueOnce({ groups: [], invalid: [{ id: 'original', revision: 2 }] })
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          refresh = resolve
        }),
    )
    .mockResolvedValue({ groups: [], invalid: [] })
  askConfirm.mockReturnValueOnce(
    new Promise((resolve) => {
      answer = resolve
    }),
  )
  const wrapper = mount(SessionIssues)
  try {
    await flushPromises()
    vi.advanceTimersByTime(15000)
    await wrapper.get('.btn-outline').trigger('click')
    refresh({ groups: [], invalid: [{ id: 'different', revision: 5 }] })
    await flushPromises()
    expect(wrapper.text()).toContain('original')
    expect(wrapper.get('.btn-outline').element.disabled).toBe(true)
    answer(true)
    await flushPromises()
    expect(syncApi.commands).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/^discard-/), [
      { id: 'original', expectedRevision: 2, record: null },
    ])
    expect(wrapper.find('[role=dialog]').exists()).toBe(false)
  } finally {
    wrapper.unmount()
    vi.useRealTimers()
  }
})

it('确认放弃前换号，不能将相同编号的另一组重叠计时提交给服务器', async () => {
  const auth = useAuthStore()
  timerApi.conflicts.mockResolvedValue({ groups: [{ id: 'shared', items }], invalid: [] })
  const wrapper = mount(SessionIssues)
  await flushPromises()
  await wrapper.findAll('input')[1].setValue(true)
  let release
  askConfirm.mockReturnValueOnce(
    new Promise((resolve) => {
      release = resolve
    }),
  )
  await wrapper.get('.btn-primary').trigger('click')
  auth.user = { id: 10 }
  await flushPromises()
  release(true)
  await flushPromises()
  wrapper.unmount()
  expect(timerApi.resolve).not.toHaveBeenCalled()
})

it('链式重叠可保留互不重叠的两条，只删除勾选放弃的桥接记录', async () => {
  const group = { id: 'overlap', items }
  timerApi.conflicts
    .mockResolvedValueOnce({ groups: [group], invalid: [] })
    .mockResolvedValue({ groups: [], invalid: [] })
  timerApi.resolve.mockResolvedValue({})
  askConfirm.mockResolvedValue(false)
  const wrapper = mount(SessionIssues)
  await flushPromises()
  // 默认全部不放弃，不能提交
  const button = () => wrapper.findAll('button').find((b) => b.text().startsWith('确认放弃'))
  expect(button().attributes('disabled')).toBeDefined()
  // 只放弃 B，A+C 互不重叠
  await wrapper.findAll('input[type="checkbox"]')[1].setValue(true)
  await wrapper.vm.$nextTick()
  expect(button().text()).toContain('确认放弃 1 条，保留 2 条')
  await button().trigger('click')
  expect(timerApi.resolve).not.toHaveBeenCalled()
  askConfirm.mockResolvedValue(true)
  await button().trigger('click')
  await flushPromises()
  expect(timerApi.resolve).toHaveBeenCalledExactlyOnceWith({
    group_id: 'overlap',
    keep_ids: ['a', 'c'],
    versions: { a: 2, b: 1, c: 3 },
    confirmed: true,
  })
  wrapper.unmount()
})
it('放弃 B 后若保留的 A+B 仍重叠则阻止提交', async () => {
  const group = { id: 'overlap', items }
  timerApi.conflicts
    .mockResolvedValueOnce({ groups: [group], invalid: [] })
    .mockResolvedValue({ groups: [], invalid: [] })
  const wrapper = mount(SessionIssues)
  await flushPromises()
  await wrapper.findAll('input[type="checkbox"]')[2].setValue(true)
  await wrapper.vm.$nextTick()
  expect(wrapper.text()).toContain('仍互相重叠')
  expect(
    wrapper
      .findAll('button')
      .find((b) => b.text().startsWith('确认放弃'))
      .attributes('disabled'),
  ).toBeDefined()
  wrapper.unmount()
})
