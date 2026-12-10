// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { roomApi } from '../src/api'
import RoomMedia from '../src/components/RoomMedia.vue'
import RoomView from '../src/views/RoomView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '4' }, name: 'room-detail' }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), back: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  roomApi: { get: vi.fn(), postMessage: vi.fn() },
  publicApi: { config: vi.fn(async () => ({ features: ['text_room', 'av_room'] })) },
}))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({
    user: { id: 1, nickname: '研友' },
    isAdmin: false,
    accessToken: 'synthetic-room-session',
  }),
}))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))

let wrapper

afterEach(() => {
  wrapper?.unmount()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('摄像头权限被拒后仍能通过房间留言板发送并看到已保存的留言', async () => {
  const capture = vi
    .fn()
    .mockRejectedValue(new DOMException('Permission denied', 'NotAllowedError'))
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: capture } })

  const room = {
    id: 4,
    capacity: 6,
    my_role: 'member',
    room_type: 'av_room',
    media_mode: 'mesh',
  }
  const content = '今天一起复习'
  const saved = {
    id: 41,
    user_id: 1,
    mine: true,
    nickname: '研友',
    content,
    created_at: '2026-12-06T08:00:00Z',
  }
  let messages = []
  roomApi.get.mockImplementation(async () => ({
    room,
    joined: true,
    members: [],
    ranking: { today: [], week: [], all: [] },
    messages,
  }))
  roomApi.postMessage.mockImplementation(async () => {
    messages = [saved]
  })

  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  const media = wrapper.getComponent(RoomMedia)
  await media.get('button.ub-btn--primary').trigger('click')
  await flushPromises()
  expect(capture).toHaveBeenCalledOnce()
  expect(capture).toHaveBeenCalledWith(expect.objectContaining({ video: expect.any(Object) }))
  expect(media.get('[role="alert"]').text()).toContain('未获得设备权限')

  const input = wrapper.get('.msg-input input')
  await input.setValue(content)
  const send = wrapper.get('button[title="发送留言"]')
  expect(send.element.disabled).toBe(false)
  await send.trigger('click')
  await flushPromises()

  expect(roomApi.postMessage).toHaveBeenCalledExactlyOnceWith(content, 4)
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.get('.msg').text()).toContain(content)
  expect(wrapper.get('.msg').text()).not.toContain('发送中')
  expect(input.element.value).toBe('')
})

it('留言已保存但刷新失败时仍显示回执，重试刷新不会重复留言', async () => {
  const room = { id: 4, capacity: 50, my_role: 'member', room_type: 'text_room' }
  const content = '今晚一起复习'
  const saved = {
    id: 42,
    user_id: 1,
    mine: true,
    nickname: '研友',
    content,
    created_at: '2026-12-07T08:00:00Z',
  }
  const state = { room, joined: true, members: [] }
  roomApi.get
    .mockReset()
    .mockResolvedValueOnce({ ...state, messages: [] })
    .mockRejectedValueOnce(new Error('网络暂不可用'))
    .mockResolvedValue({ ...state, messages: [saved] })
  roomApi.postMessage.mockReset().mockResolvedValue(saved)

  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  const input = wrapper.get('.msg-input input')
  await input.setValue(content)
  await wrapper.get('button[title="发送留言"]').trigger('click')
  await flushPromises()

  expect(roomApi.postMessage).toHaveBeenCalledExactlyOnceWith(content, 4)
  expect(wrapper.get('.b-sync-bar').text()).toContain('同步失败')
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.get('.msg').text()).toContain(content)
  expect(wrapper.get('.msg').text()).not.toContain('发送中')
  expect(input.element.value).toBe('')

  await wrapper.get('.b-sync-bar button').trigger('click')
  await flushPromises()
  expect(wrapper.find('.b-sync-bar').exists()).toBe(false)
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.get('.msg').text()).toContain(content)
  expect(roomApi.postMessage).toHaveBeenCalledOnce()
})

it('旧轮询返回且随后刷新失败时保留已确认留言，恢复后按服务器 ID 合并', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const room = { id: 4, capacity: 50, my_role: 'member', room_type: 'text_room' }
  const content = '等网络恢复后一起复习'
  const saved = {
    id: 43,
    user_id: 1,
    mine: true,
    nickname: '研友',
    content,
    created_at: '2026-12-07T08:00:00Z',
  }
  const state = { room, joined: true, members: [], messages: [] }
  let finishOldPoll
  const oldPoll = new Promise((resolve) => {
    finishOldPoll = resolve
  })
  roomApi.get
    .mockReset()
    .mockResolvedValueOnce(state)
    .mockReturnValueOnce(oldPoll)
    .mockRejectedValueOnce(new Error('网络暂不可用'))
    .mockResolvedValue({ ...state, messages: [saved] })
  roomApi.postMessage.mockReset().mockResolvedValue(saved)

  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  vi.advanceTimersByTime(5000)
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  await wrapper.get('.msg-input input').setValue(content)
  await wrapper.get('button[title="发送留言"]').trigger('click')
  await flushPromises()

  expect(wrapper.get('.msg').text()).toContain(content)
  expect(roomApi.postMessage).toHaveBeenCalledExactlyOnceWith(content, 4)
  finishOldPoll(state)
  await flushPromises()

  expect(wrapper.get('.b-sync-bar').text()).toContain('同步失败')
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.get('.msg').text()).toContain(content)

  await wrapper.get('.b-sync-bar button').trigger('click')
  await flushPromises()
  expect(wrapper.find('.b-sync-bar').exists()).toBe(false)
  expect(wrapper.findAll('.msg')).toHaveLength(1)
  expect(wrapper.get('.msg').text()).toContain(content)
  expect(roomApi.postMessage).toHaveBeenCalledOnce()
})
