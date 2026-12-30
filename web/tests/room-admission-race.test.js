// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import RoomView from '../src/views/RoomView.vue'
import { roomApi } from '../src/api'
import { useStudyRoomStore } from '../src/stores/studyRoom'
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '5' }, name: 'room-detail' }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}))
vi.mock('../src/api', () => ({ roomApi: { get: vi.fn(), preview: vi.fn() } }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 }, isAdmin: false }) }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))
let wrapper
afterEach(() => {
  wrapper?.unmount()
  sessionStorage.clear()
  vi.clearAllMocks()
  vi.useRealTimers()
})
const joined = {
  room: { id: 5, name: '自习室甲', my_role: 'member', capacity: 20 },
  joined: true,
  members: [{ user_id: 7, nickname: '同房研友', presence: { status: 'idle' }, online: true }],
  messages: [
    {
      id: 2,
      user_id: 7,
      nickname: '同房研友',
      content: '房间留言',
      created_at: '2026-12-01T00:00:00Z',
    },
  ],
}
it('浏览和轮询不切换位置，明确进入及离开共学不影响席位', async () => {
  vi.useFakeTimers()
  const study = useStudyRoomStore()
  study.enter({ id: 8, name: '自习室乙' }, 1)
  roomApi.get.mockResolvedValue(joined)
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(study.room.id).toBe(8)
  const action = () => wrapper.get('.visit-toggle')
  expect(action().text()).toContain('切换到本房间共学')
  await action().trigger('click')
  expect(study.room.id).toBe(5)
  expect(action().text()).toBe('离开共学')
  await action().trigger('click')
  await vi.advanceTimersByTimeAsync(5500)
  await flushPromises()
  expect(study.room).toBeNull()
  expect(action().text()).toBe('进入共学')
  expect(wrapper.text()).toContain('同房研友')
})
it('移出后预览未返回即撤下成员、留言、管理弹层和共学位置', async () => {
  vi.useFakeTimers()
  const study = useStudyRoomStore()
  study.enter(joined.room, 1)
  roomApi.get.mockResolvedValueOnce(joined).mockRejectedValue({ status: 403 })
  let finish
  roomApi.preview.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('房间留言')
  await wrapper.get('[aria-label="房间设置"]').trigger('click')
  expect(wrapper.find('.room-manage-sheet').exists()).toBe(true)
  await vi.advanceTimersByTimeAsync(5100)
  await flushPromises()
  expect(roomApi.preview).toHaveBeenCalledTimes(1)
  expect(wrapper.text()).not.toContain('同房研友')
  expect(wrapper.text()).not.toContain('房间留言')
  expect(wrapper.find('.room-manage-sheet').exists()).toBe(false)
  expect(study.room).toBeNull()
  finish({ room: { id: 5, visibility: 'private' }, joined: false, join_required: true })
  await flushPromises()
  expect(wrapper.text()).toContain('凭房间码直接加入')
})
it('详情请求被拒后恰好审批通过，预览显示已入房时不能永远卡在骨架屏', async () => {
  vi.useFakeTimers()
  roomApi.get.mockRejectedValueOnce({ status: 403, message: '尚未加入' }).mockResolvedValue({
    room: { id: 5, name: '审批通过的房间', capacity: 4 },
    joined: true,
    members: [],
    messages: [],
  })
  roomApi.preview.mockResolvedValue({ joined: true, room: { id: 5 } })
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  await flushPromises()
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  expect(wrapper.find('.page-skeleton').exists()).toBe(false)
  expect(wrapper.text()).toContain('审批通过的房间')
})
