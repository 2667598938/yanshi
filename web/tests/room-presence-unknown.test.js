// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { roomApi } from '../src/api'
import RoomView from '../src/views/RoomView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '4' }, name: 'room-detail' }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), back: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  roomApi: { get: vi.fn() },
  publicApi: { config: vi.fn(async () => ({ features: ['text_room', 'av_room'] })) },
}))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1 }, isAdmin: false }),
}))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))

let wrapper

afterEach(() => {
  wrapper?.unmount()
})

it.each([
  ['明确离线', { online: false, presence: { status: 'offline' } }, '离线'],
  ['整个状态缺失', {}, '待确认'],
  ['只有旧在线标记', { online: false }, '待确认'],
  ['在线标记无明确状态', { online: true, presence: {} }, '待确认'],
  ['明确未知', { online: false, presence: { status: 'unknown' } }, '待确认'],
  ['过期状态', { online: false, presence: { status: 'stale' } }, '待确认'],
  ['隐私中', { online: false, presence: { status: 'private' } }, '隐私中'],
  ['未确认共享', { online: false, presence: { status: 'unshared' } }, '未确认本房间共享'],
  ['已授权在线', { online: true, presence: { status: 'online' } }, '在线'],
  [
    '已授权专注',
    { online: true, presence: { status: 'focusing', subject_name: '数学', focus_sec: 300 } },
    '专注中 · 数学 5m',
  ],
])('%s的成员卡显示实际状态', async (_, presenceFields, expected) => {
  roomApi.get.mockResolvedValue({
    room: { id: 4, capacity: 6, my_role: 'member' },
    joined: true,
    members: [{ user_id: 2, nickname: '合成研友', ...presenceFields }],
    ranking: { today: [], week: [], all: [] },
    messages: [],
  })

  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()

  const card = wrapper.get('.b-seat-card.filled')
  expect(card.get('.seat-name').text()).toContain('合成研友')
  expect(card.get('.seat-state').text()).toBe(expected)
})
