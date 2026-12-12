// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import RoomView from '../src/views/RoomView.vue'
import { roomApi } from '../src/api'
import { confirmState, confirmCancel, confirmOk } from '../src/composables/useConfirm'
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '1' }, name: 'room-detail' }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), back: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  roomApi: {
    get: vi.fn(),
    postMessage: vi.fn(),
    deleteMessage: vi.fn(),
    leave: vi.fn(),
    applies: vi.fn(),
    dissolve: vi.fn(),
  },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 }, isAdmin: false }) }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))
it('房间首屏请求在离开页面后返回，不重建轮询和心跳', async () => {
  vi.useFakeTimers()
  let resolve
  roomApi.get.mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r
      }),
  )
  const spy = vi.spyOn(window, 'addEventListener')
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  wrapper.unmount()
  const timers = vi.getTimerCount()
  resolve({ room: { id: 1, capacity: 4 }, joined: true, members: [], messages: [] })
  await flushPromises()
  expect(vi.getTimerCount()).toBe(timers)
  expect(spy.mock.calls.filter(([name]) => name === 'beforeunload')).toHaveLength(0)
  vi.restoreAllMocks()
  vi.useRealTimers()
})
it('留言先本地出现，发送失败回滚并还原输入', async () => {
  roomApi.get.mockResolvedValue({
    room: { id: 1, capacity: 4, my_role: 'member' },
    joined: true,
    members: [],
    ranking: { today: [], week: [], all: [] },
    messages: [],
  })
  let rejectPost
  roomApi.postMessage.mockImplementation(
    () =>
      new Promise((_, reject) => {
        rejectPost = reject
      }),
  )
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  const input = wrapper.find('.msg-input input')
  await input.setValue('今晚一起冲')
  await wrapper.find('.msg-input button').trigger('click')
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.text()).toContain('发送中…')
  rejectPost(new Error('网络异常'))
  await flushPromises()
  expect(wrapper.findAll('.msg')).toHaveLength(0)
  expect(input.element.value).toBe('今晚一起冲')
  wrapper.unmount()
})

it('删除留言失败时不能覆盖轮询期间新到的其他留言', async () => {
  vi.useFakeTimers()
  const first = {
    id: 1,
    user_id: 1,
    mine: true,
    nickname: '我',
    content: '旧留言',
    created_at: '2026-10-29T01:00:00Z',
  }
  const newer = {
    id: 2,
    user_id: 2,
    mine: false,
    nickname: '研友',
    content: '轮询新到的留言',
    created_at: '2026-10-29T01:01:00Z',
  }
  const data = {
    room: { id: 1, capacity: 4, my_role: 'member' },
    joined: true,
    members: [],
    ranking: { today: [], week: [], all: [] },
  }
  roomApi.get
    .mockResolvedValueOnce({ ...data, messages: [first] })
    .mockResolvedValue({ ...data, messages: [first, newer] })
  let reject
  roomApi.deleteMessage.mockImplementationOnce(
    () =>
      new Promise((_, fail) => {
        reject = fail
      }),
  )
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    await wrapper.get('.msg-del').trigger('click')
    await vi.advanceTimersByTimeAsync(15000)
    await flushPromises()
    expect(wrapper.text()).toContain('轮询新到的留言')
    reject(new Error('删除失败'))
    await flushPromises()
    expect(wrapper.text()).toContain('旧留言')
    expect(wrapper.text()).toContain('轮询新到的留言')
  } finally {
    wrapper.unmount()
    vi.useRealTimers()
  }
})

it('席位按加入顺序展示并标席号，在线不顶到前面', async () => {
  // 加入顺序：先到（离线）→ 后到（在线）→ 我（在线）。旧逻辑按在线/本人重排，
  // 会把后到顶到前面；新逻辑保持加入顺序，席号 1/2/3 与后端 seat 一致。
  const members = [
    {
      user_id: 2,
      seat: 1,
      nickname: '先到',
      role: 'member',
      online: false,
      presence: { status: 'offline' },
      today_sec: 0,
      streak: 0,
      target_school: '',
      figure_id: 'figure-1',
      avatar_key: '',
    },
    {
      user_id: 3,
      seat: 2,
      nickname: '后到',
      role: 'member',
      online: true,
      presence: { status: 'online', subject_name: '数学' },
      today_sec: 600,
      streak: 2,
      target_school: '',
      figure_id: 'figure-1',
      avatar_key: '',
    },
    {
      user_id: 1,
      seat: 3,
      nickname: '我',
      role: 'member',
      online: true,
      presence: { status: 'focusing', subject_name: '英语', focus_sec: 300 },
      today_sec: 900,
      streak: 1,
      target_school: '',
      figure_id: 'figure-1',
      avatar_key: '',
    },
  ]
  roomApi.get.mockResolvedValue({
    room: { id: 1, capacity: 20, my_role: 'member' },
    joined: true,
    members,
    ranking: { today: [], week: [], all: [] },
    messages: [],
  })
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.findAll('.seat-no').map((el) => el.text())).toEqual(['1号席', '2号席', '3号席'])
  const names = wrapper.findAll('.seat-name').map((el) => el.text())
  expect(names[0]).toContain('先到')
  expect(names[1]).toContain('后到')
  expect(names[2]).toContain('我')
  expect(wrapper.findAll('.seat-card.filled')).toHaveLength(2) // 本人那席是 .me，不是 .filled
  expect(wrapper.findAll('.seat-card.me')).toHaveLength(1)
  wrapper.unmount()
})

it('解散只确认一次，提交期间禁用；失败后仍可重试原房间', async () => {
  roomApi.get.mockResolvedValue({
    room: { id: 1, name: '数学自习室', capacity: 4, my_role: 'owner' },
    joined: true,
    members: [],
    messages: [],
  })
  roomApi.applies.mockResolvedValue({ items: [] })
  let rejectDissolve
  roomApi.dissolve
    .mockReset()
    .mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          rejectDissolve = reject
        }),
    )
    .mockResolvedValueOnce({})
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    await wrapper.get('[aria-label="房间设置"]').trigger('click')
    const dissolve = wrapper.findAll('button').find((button) => button.text() === '解散自习室')
    await dissolve.trigger('click')
    await dissolve.trigger('click')
    expect(confirmState.visible).toBe(true)
    confirmCancel()
    await flushPromises()
    expect(confirmState.visible).toBe(false)
    expect(roomApi.dissolve).not.toHaveBeenCalled()

    await dissolve.trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.dissolve).toHaveBeenCalledExactlyOnceWith(1)
    expect(dissolve.element.disabled).toBe(true)
    await dissolve.trigger('click')
    expect(confirmState.visible).toBe(false)

    rejectDissolve(new Error('网络暂不可用'))
    await flushPromises()
    expect(dissolve.element.disabled).toBe(false)
    await dissolve.trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.dissolve.mock.calls).toEqual([[1], [1]])
  } finally {
    while (confirmState.visible) confirmCancel()
    wrapper.unmount()
  }
})

it('房间页已离开时，晚到的确认不会解散刚才的房间', async () => {
  roomApi.get.mockResolvedValue({
    room: { id: 1, name: '数学自习室', capacity: 4, my_role: 'owner' },
    joined: true,
    members: [],
    messages: [],
  })
  roomApi.applies.mockResolvedValue({ items: [] })
  roomApi.dissolve.mockReset().mockResolvedValue({})
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  await wrapper.get('[aria-label="房间设置"]').trigger('click')
  const dissolve = wrapper.findAll('button').find((button) => button.text() === '解散自习室')
  await dissolve.trigger('click')
  wrapper.unmount()
  confirmOk()
  await flushPromises()
  expect(roomApi.dissolve).not.toHaveBeenCalled()
})

it('退出只保留一个确认和请求，取消或失败后可重试', async () => {
  roomApi.get.mockResolvedValue({
    room: { id: 1, capacity: 4, my_role: 'member' },
    joined: true,
    members: [],
    messages: [],
  })
  let rejectLeave
  roomApi.leave
    .mockReset()
    .mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          rejectLeave = reject
        }),
    )
    .mockResolvedValueOnce({})
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    await wrapper.get('[aria-label="房间设置"]').trigger('click')
    const leave = wrapper.findAll('button').find((button) => button.text() === '退出房间并停止同步')
    await leave.trigger('click')
    await leave.trigger('click')
    expect(confirmState.visible).toBe(true)
    confirmCancel()
    await flushPromises()
    expect(confirmState.visible).toBe(false)
    expect(roomApi.leave).not.toHaveBeenCalled()

    await leave.trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.leave).toHaveBeenCalledExactlyOnceWith(1)
    expect(leave.element.disabled).toBe(true)
    await leave.trigger('click')
    expect(confirmState.visible).toBe(false)

    rejectLeave(new Error('网络暂不可用'))
    await flushPromises()
    expect(leave.element.disabled).toBe(false)
    await leave.trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.leave).toHaveBeenCalledTimes(2)
  } finally {
    while (confirmState.visible) confirmCancel()
    wrapper.unmount()
  }
})

it('连续刷新失败标明房间数据尚未更新，自动恢复后保留留言草稿', async () => {
  vi.useFakeTimers()
  const data = {
    room: { id: 1, capacity: 4, my_role: 'member', online_count: 2 },
    joined: true,
    members: [
      { user_id: 1, nickname: '测试会员', seat: 1, online: true, presence: { status: 'focusing' } },
    ],
    messages: [],
  }
  roomApi.get
    .mockReset()
    .mockResolvedValueOnce(data)
    .mockRejectedValueOnce(new Error('网络异常'))
    .mockRejectedValueOnce(new Error('网络异常'))
    .mockResolvedValue({ ...data, room: { ...data.room, online_count: 1 } })
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    const draft = wrapper.get('.msg-input input')
    await draft.setValue('尚未发出的提纲')
    for (let i = 0; i < 2; i++) {
      await vi.advanceTimersByTimeAsync(5000)
      await flushPromises()
      expect(wrapper.get('.sync-bar').text()).toContain('成员状态和留言尚未更新')
      expect(wrapper.get('.rs-label').text()).toContain('上次同步')
      expect(wrapper.get('.seat-state').text()).toContain('上次同步：专注中')
      expect(wrapper.get('.seat-state .state-dot').classes()).not.toContain('live')
      expect(draft.element.value).toBe('尚未发出的提纲')
    }
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()
    expect(wrapper.find('.sync-bar').exists()).toBe(false)
    expect(wrapper.get('.seat-state').text()).not.toContain('上次同步')
    expect(wrapper.get('.seat-state .state-dot').classes()).toContain('live')
    expect(wrapper.get('.rs-num').text()).toBe('1')
    expect(wrapper.get('.rs-label').text()).not.toContain('上次同步')
    expect(draft.element.value).toBe('尚未发出的提纲')
  } finally {
    wrapper.unmount()
    vi.useRealTimers()
  }
})
