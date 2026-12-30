// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import RoomView from '../src/views/RoomView.vue'
import { toastState } from '../src/composables/useToast'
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
    newCode: vi.fn(),
    kick: vi.fn(),
    offerTransfer: vi.fn(),
    decideTransfer: vi.fn(),
  },
}))
const session = vi.hoisted(() => ({ user: { id: 1 }, sessionGeneration: 1, isAdmin: false }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => session }))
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

function transferRoom(owner, pendingId) {
  return {
    room: {
      id: 1,
      name: '数学自习室',
      capacity: 4,
      my_role: owner ? 'owner' : 'member',
      sharing_confirmed: true,
      code: owner ? 'ABCDEF' : '',
      transfer_revision: owner ? pendingId || 0 : undefined,
      transfer: pendingId
        ? {
            id: pendingId,
            recipient_id: owner ? 2 : 1,
            revision: 1,
            deadline: '2030-01-01T10:20:00Z',
          }
        : undefined,
    },
    joined: true,
    members: [
      { user_id: 1, nickname: '小林', role: owner ? 'owner' : 'member' },
      { user_id: 2, nickname: '小周', role: owner ? 'member' : 'owner' },
    ],
    messages: [],
  }
}

it('发起房主转让需本人确认，撤回前保留管理权，原房主在角色变化时关闭管理面板', async () => {
  roomApi.get.mockResolvedValue(transferRoom(true))
  roomApi.applies.mockResolvedValue({ items: [] })
  roomApi.offerTransfer.mockReset().mockResolvedValue({ id: 42 })
  roomApi.decideTransfer.mockReset().mockResolvedValue({})
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    await wrapper.get('.gear').trigger('click')
    const offer = wrapper.findAll('button').find((x) => x.text() === '转让房主')
    await offer.trigger('click')
    expect(confirmState.message).toContain('小周')
    confirmCancel()
    await flushPromises()
    expect(roomApi.offerTransfer).not.toHaveBeenCalled()
    await offer.trigger('click')
    roomApi.get.mockResolvedValue(transferRoom(true, 42))
    confirmOk()
    await flushPromises()
    expect(roomApi.offerTransfer).toHaveBeenCalledExactlyOnceWith(1, 2, 0)
    expect(wrapper.get('.transfer-card').text()).toContain('小周')
    await wrapper.get('.transfer-card button').trigger('click')
    roomApi.get.mockResolvedValue(transferRoom(true))
    confirmOk()
    await flushPromises()
    expect(roomApi.decideTransfer).toHaveBeenCalledExactlyOnceWith(42, 'cancel', 1)
    expect(wrapper.find('.transfer-card').exists()).toBe(false)
    await wrapper.get('.gear').trigger('click')
    expect(wrapper.text()).toContain('ABCDEF')
    roomApi.get.mockResolvedValue(transferRoom(false))
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    expect(wrapper.find('.room-manage-sheet').exists()).toBe(false)
    await wrapper.get('.gear').trigger('click')
    expect(wrapper.text()).not.toContain('ABCDEF')
    expect(wrapper.text()).not.toContain('转让房主')
  } finally {
    wrapper.unmount()
  }
})

it('邀请已变更时旧确认无效，提交响应丢失后回读最新角色', async () => {
  roomApi.get.mockResolvedValue(transferRoom(false, 42))
  roomApi.decideTransfer.mockReset().mockRejectedValue(new Error('网络异常'))
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    const accept = wrapper.get('.transfer-card .btn-primary')
    await accept.trigger('click')
    roomApi.get.mockResolvedValue(transferRoom(false, 43))
    window.dispatchEvent(new Event('online'))
    await flushPromises()
    confirmOk()
    await flushPromises()
    expect(roomApi.decideTransfer).not.toHaveBeenCalled()
    await accept.trigger('click')
    await accept.trigger('click')
    roomApi.get.mockResolvedValue(transferRoom(true))
    confirmOk()
    await flushPromises()
    expect(roomApi.decideTransfer).toHaveBeenCalledExactlyOnceWith(43, 'accept', 1)
    expect(confirmState.visible).toBe(false)
    expect(wrapper.find('.transfer-card').exists()).toBe(false)
    await wrapper.get('.gear').trigger('click')
    expect(wrapper.text()).toContain('房间管理')
  } finally {
    wrapper.unmount()
  }
})

async function openTransferRoom(data) {
  toastState.list.splice(0)
  roomApi.get.mockResolvedValue(data)
  roomApi.applies.mockResolvedValue({ items: [] })
  const wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  return wrapper
}

async function receiveRoom(data) {
  roomApi.get.mockResolvedValue(data)
  window.dispatchEvent(new Event('online'))
  await flushPromises()
}

it('发出邀请后另一窗口已撤回，回执不能提示仍在等待确认', async () => {
  const pending = Promise.withResolvers()
  roomApi.offerTransfer.mockReset().mockReturnValue(pending.promise)
  const wrapper = await openTransferRoom(transferRoom(true))
  try {
    await wrapper.get('.gear').trigger('click')
    await wrapper
      .findAll('button')
      .find((x) => x.text() === '转让房主')
      .trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.offerTransfer).toHaveBeenCalledExactlyOnceWith(1, 2, 0)
    const cancelled = transferRoom(true)
    cancelled.room.transfer_revision = 42
    roomApi.get.mockResolvedValue(cancelled)
    roomApi.get.mockClear()
    pending.resolve({ id: 42, state: 'pending', revision: 1 })
    await flushPromises()
    expect(roomApi.get).toHaveBeenCalledTimes(1)
    expect(wrapper.find('.transfer-card').exists()).toBe(false)
    expect(toastState.list.map((t) => t.msg)).not.toContain('已发出邀请，等待对方确认')
  } finally {
    wrapper.unmount()
  }
})

it.each(['成功', '失败'])(
  '接任后已发出下一份邀请，迟到的%s回执不能打断新的管理操作',
  async (outcome) => {
    const pending = Promise.withResolvers()
    roomApi.decideTransfer.mockReset().mockReturnValue(pending.promise)
    const wrapper = await openTransferRoom(transferRoom(false, 42))
    try {
      await wrapper.get('.transfer-card .btn-primary').trigger('click')
      confirmOk()
      await flushPromises()
      expect(roomApi.decideTransfer).toHaveBeenCalledExactlyOnceWith(42, 'accept', 1)
      await receiveRoom(transferRoom(true, 43))
      await wrapper.get('.gear').trigger('click')
      const name = '.room-manage-sheet input[maxlength="20"]'
      await wrapper.get(name).setValue('新房间名称')
      if (outcome === '成功') pending.resolve({ id: 42, state: 'accepted', revision: 2 })
      else pending.reject(new Error('过期请求超时'))
      await flushPromises()
      expect(wrapper.get(name).element.value).toBe('新房间名称')
      expect(wrapper.get('.transfer-card').text()).toContain('小周')
      expect(toastState.list).toEqual([])
    } finally {
      wrapper.unmount()
    }
  },
)

it.each(['确认前换号', '提交后重新登录'])('%s时不跨会话提交或回读转让', async (phase) => {
  const pending = Promise.withResolvers()
  roomApi.decideTransfer.mockReset().mockReturnValue(pending.promise)
  const wrapper = await openTransferRoom(transferRoom(false, 42))
  try {
    await wrapper.get('.transfer-card .btn-primary').trigger('click')
    if (phase === '确认前换号') session.user.id = 3
    confirmOk()
    await flushPromises()
    expect(roomApi.decideTransfer).toHaveBeenCalledTimes(phase === '确认前换号' ? 0 : 1)
    roomApi.get.mockClear()
    session.sessionGeneration++
    pending.resolve({ id: 42, state: 'accepted', revision: 2 })
    await flushPromises()
    expect(roomApi.get).not.toHaveBeenCalled()
    expect(toastState.list).toEqual([])
  } finally {
    wrapper.unmount()
    session.user.id = 1
    session.sessionGeneration = 1
  }
})

it.each([
  ['解散自习室', 'dissolve'],
  ['更换房间码', 'newCode'],
  ['移出成员', 'kick'],
])('房主转出再接任后，旧的「%s」确认失效', async (label, method) => {
  roomApi[method].mockReset().mockResolvedValue({})
  const wrapper = await openTransferRoom(transferRoom(true))
  try {
    await wrapper.get('.gear').trigger('click')
    await wrapper
      .findAll('button')
      .find((x) => x.text() === label)
      .trigger('click')
    expect(confirmState.visible).toBe(true)
    await receiveRoom(transferRoom(false))
    const back = transferRoom(true)
    back.room.transfer_revision = 44
    await receiveRoom(back)
    confirmOk()
    await flushPromises()
    expect(roomApi[method]).not.toHaveBeenCalled()
  } finally {
    wrapper.unmount()
  }
})

it('确认接任后等最新角色回读完成才提示成功', async () => {
  const detail = Promise.withResolvers()
  roomApi.decideTransfer.mockReset().mockResolvedValue({ id: 42, state: 'accepted', revision: 2 })
  const wrapper = await openTransferRoom(transferRoom(false, 42))
  try {
    roomApi.get.mockReturnValueOnce(detail.promise)
    await wrapper.get('.transfer-card .btn-primary').trigger('click')
    confirmOk()
    await flushPromises()
    expect(toastState.list).toEqual([])
    const accepted = transferRoom(true)
    accepted.room.transfer_revision = 42
    detail.resolve(accepted)
    await flushPromises()
    expect(toastState.list.map((t) => t.msg)).toEqual(['你已成为房主，房间码已更换'])
    await wrapper.get('.gear').trigger('click')
    expect(wrapper.get('.sheet-title').text()).toBe('房间管理')
  } finally {
    wrapper.unmount()
  }
})

it('管理面板重开后，旧申请列表的错误和旧房间码不得写入新面板', async () => {
  const previous = Promise.withResolvers()
  const code = Promise.withResolvers()
  roomApi.newCode.mockReset().mockReturnValue(code.promise)
  const wrapper = await openTransferRoom(transferRoom(true))
  try {
    roomApi.applies
      .mockReturnValueOnce(previous.promise)
      .mockResolvedValue({ items: [{ id: 9, nickname: '新申请' }] })
    await wrapper.get('.gear').trigger('click')
    await wrapper
      .findAll('button')
      .find((x) => x.text() === '更换房间码')
      .trigger('click')
    confirmOk()
    await flushPromises()
    expect(roomApi.newCode).toHaveBeenCalledExactlyOnceWith(1)
    await receiveRoom(transferRoom(false))
    const back = transferRoom(true)
    back.room.transfer_revision = 44
    await receiveRoom(back)
    await wrapper.get('.gear').trigger('click')
    await flushPromises()
    expect(wrapper.get('.am-name').text()).toContain('新申请')
    previous.reject(new Error('旧申请读取失败'))
    code.resolve({ code: 'OLD123' })
    await flushPromises()
    expect(wrapper.get('.am-name').text()).toContain('新申请')
    expect(wrapper.get('.room-manage-sheet').text()).not.toContain('OLD123')
    expect(toastState.list).toEqual([])
  } finally {
    wrapper.unmount()
  }
})
