// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import MessagesView from '../src/features/notifications/pages/MessagesView.vue'
import { messageApi } from '../src/api'
import { useLiveEventsStore } from '../src/features/notifications/stores/liveEvents'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/features/notifications/stores/notifications', () => ({
  useNotificationsStore: () => ({ unread: 55, refresh: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  messageApi: { list: vi.fn(), read: vi.fn(), readAll: vi.fn() },
}))

vi.mock('../src/features/notifications/stores/liveEvents', () => ({
  useLiveEventsStore: vi.fn(),
}))

it('消息中心可加载更早消息，并说明未读数与全部已读的范围', async () => {
  useLiveEventsStore.mockReturnValue(reactive({ messagesSeq: 0 }))
  const newest = Array.from({ length: 50 }, (_, i) => ({
    id: 55 - i,
    title: `消息${55 - i}`,
    content: '内容',
    kind: 'system',
    is_read: false,
    created_at: '2026-10-26T00:00:00Z',
  }))
  const older = Array.from({ length: 5 }, (_, i) => ({
    id: 5 - i,
    title: `消息${5 - i}`,
    content: '内容',
    kind: 'system',
    is_read: false,
    created_at: '2026-10-25T00:00:00Z',
  }))
  messageApi.list.mockResolvedValueOnce(newest).mockResolvedValueOnce(older)
  const wrapper = mount(MessagesView)
  await flushPromises()
  expect(wrapper.text()).toContain('当前显示最近 50 条')
  expect(wrapper.text()).toContain('全部已读”会标记账号内全部消息')
  expect(wrapper.text()).toContain('包含尚未加载的更早消息')
  const more = wrapper.findAll('button').find((b) => b.text() === '加载更早消息')
  expect(more).toBeTruthy()
  await more.trigger('click')
  await flushPromises()
  expect(messageApi.list).toHaveBeenLastCalledWith(50, 6)
  expect(wrapper.findAll('.msg-row')).toHaveLength(55)
  expect(wrapper.text()).toContain('消息1')
  wrapper.unmount()
})

it('详情打开时合并多次刷新请求，关闭详情后补读，列表就绪后再响应重连', async () => {
  const live = reactive({ messagesSeq: 0 })
  useLiveEventsStore.mockReturnValue(live)
  const first = { id: 1, title: '正在阅读', kind: 'system', is_read: true }
  const second = { id: 2, title: '阅读期间收到', kind: 'system', is_read: false }
  const third = { id: 3, title: '重连前收到', kind: 'system', is_read: false }
  messageApi.list.mockClear()
  messageApi.list
    .mockResolvedValueOnce([first])
    .mockResolvedValueOnce([second, first])
    .mockResolvedValueOnce([third, second, first])
  const wrapper = mount(MessagesView)
  await flushPromises()
  await wrapper.get('.msg-row').trigger('click')
  live.messagesSeq += 2
  await flushPromises()
  expect(wrapper.get('.detail-title').text()).toBe(first.title)
  expect(messageApi.list).toHaveBeenCalledTimes(1)
  await wrapper.get('.sheet button').trigger('click')
  await flushPromises()
  expect(messageApi.list).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.msg-title').text()).toBe(second.title)
  live.messagesSeq += 1
  await flushPromises()
  expect(wrapper.get('.msg-title').text()).toBe(third.title)
  wrapper.unmount()
})

it('T194 列表 503 后自动补读，卸载后不再重试', async () => {
  vi.useFakeTimers()
  useLiveEventsStore.mockReturnValue(reactive({ messagesSeq: 0 }))
  const unavailable = Object.assign(new Error('暂时不可用'), { status: 503 })
  messageApi.list
    .mockReset()
    .mockRejectedValueOnce(unavailable)
    .mockResolvedValueOnce([{ id: 88, title: '已恢复', kind: 'system', is_read: false }])
  const view = mount(MessagesView)
  try {
    await flushPromises()
    expect(view.text()).not.toContain('还没有消息')
    expect(messageApi.list).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(2200)
    await flushPromises()
    expect(view.text()).toContain('已恢复')
  } finally {
    view.unmount()
    vi.useRealTimers()
  }
})
