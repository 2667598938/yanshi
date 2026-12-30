// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { ref, reactive, nextTick } from 'vue'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import { useGroupPresence } from '../src/composables/useGroupPresence'
import { useStudyRoomStore } from '../src/stores/studyRoom'
import { roomApi } from '../src/api'
import GroupLearningView from '../src/views/GroupLearningView.vue'
const mocks = vi.hoisted(() => ({
  auth: null,
  timer: null,
  route: null,
  presence: vi.fn(),
  members: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRoute: () => mocks.route, useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => mocks.auth }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => mocks.timer }))
vi.mock('../src/stores/subjects', () => ({
  useSubjectsStore: () => ({ byId: { math: { name: '数学' } } }),
}))
vi.mock('../src/api', () => ({
  roomApi: { list: vi.fn().mockResolvedValue([]) },
  groupApi: { presence: mocks.presence, members: mocks.members },
}))
let wrapper
beforeEach(() => {
  sessionStorage.clear()
  mocks.auth = reactive({ user: { id: 2 }, isLoggedIn: true, accessToken: 'test' })
  mocks.timer = reactive({
    current: { subjectId: 'math', startedAt: 1000, mode: 'timer' },
    isResting: false,
    isPaused: false,
  })
  mocks.route = reactive({ name: 'room-detail', params: { id: 2 }, fullPath: '/rooms/2' })
  mocks.presence.mockResolvedValue({})
  mocks.presence.mockClear()
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.restoreAllMocks()
})
function mountPresence() {
  wrapper = mount({
    setup() {
      useGroupPresence()
      return {}
    },
    template: '<div />',
  })
}
it('登录时不把固定成员资格当作共学位置，离开后刷新也不自动重进', async () => {
  roomApi.list.mockResolvedValue([{ id: 8, name: '固定席位', joined: true }])
  const room = useStudyRoomStore()
  mountPresence()
  await flushPromises()
  expect(room.room).toBeNull()
  expect(mocks.presence).toHaveBeenLastCalledWith(expect.objectContaining({ room_id: null }))
  room.enter({ id: 8, name: '固定席位' }, 2)
  await flushPromises()
  room.leave()
  await flushPromises()
  wrapper.unmount()
  mountPresence()
  await flushPromises()
  expect(room.room).toBeNull()
})
it('慢心跳期间离开并重进同一房间，旧回执不能清除新位置，立即补报最新状态', async () => {
  const room = useStudyRoomStore()
  const target = { id: 2, name: '数学共学' }
  room.enter(target, 2)
  let finish
  mocks.presence.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  mountPresence()
  await flushPromises()
  room.leave()
  await nextTick()
  mocks.timer.current = null
  room.enter(target, 2)
  await nextTick()
  expect(mocks.presence).toHaveBeenCalledTimes(1)
  finish({ roomId: null })
  await flushPromises()
  expect(room.room?.id).toBe(2)
  expect(mocks.presence).toHaveBeenCalledTimes(2)
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ room_id: 2, status: 'idle' }),
  )
})
it('整页跳转先触发 pagehide 时，旧页面不再用后台心跳覆盖离线，页面恢复后重新上报', async () => {
  vi.useFakeTimers()
  const send = vi.spyOn(globalThis, 'fetch').mockResolvedValue({})
  useStudyRoomStore().enter({ id: 2, name: '数学共学' }, 2)
  mountPresence()
  await flushPromises()
  const device = mocks.presence.mock.calls[0][0].device_id
  window.dispatchEvent(new Event('pagehide'))
  expect(JSON.parse(send.mock.calls.at(-1)[1].body)).toEqual({
    device_id: device,
    status: 'offline',
    position_epoch: 0,
    position_seq: mocks.presence.mock.calls[0][0].position_seq + 1,
  })
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  window.dispatchEvent(new Event('yanshi:presence'))
  await vi.advanceTimersByTimeAsync(20000)
  expect(mocks.presence).toHaveBeenCalledTimes(1)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  window.dispatchEvent(new Event('pageshow'))
  await flushPromises()
  expect(mocks.presence).toHaveBeenCalledTimes(2)
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ room_id: 2, status: 'focusing' }),
  )
})
it('共学独立于路由，切后台暂离，显式离开才清除位置', async () => {
  useStudyRoomStore().enter({ id: 2, name: '数学共学' }, 2)
  mountPresence()
  await flushPromises()
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ device_id: expect.any(String), room_id: 2, status: 'focusing' }),
  )
  mocks.route.name = 'tasks'
  mocks.route.fullPath = '/tasks'
  await nextTick()
  await flushPromises()
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ room_id: 2, status: 'focusing' }),
  )
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ room_id: 2, status: 'away' }),
  )
  useStudyRoomStore().leave()
  await nextTick()
  await flushPromises()
  expect(mocks.presence).toHaveBeenLastCalledWith(
    expect.objectContaining({ room_id: null, status: 'away' }),
  )
})
it('组员卡片展示状态及房间，隐私成员只显示隐藏位置', async () => {
  mocks.members.mockResolvedValue([
    {
      id: 3,
      nickname: '好友甲',
      status: 'focusing',
      statusText: '专注中',
      isOnline: true,
      roomName: '数学自习室',
    },
    {
      id: 4,
      nickname: '好友乙',
      status: 'private',
      statusText: '隐私中',
      is_private_mode: true,
      isOnline: null,
      roomName: null,
    },
  ])
  wrapper = mount(GroupLearningView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('专注中')
  expect(wrapper.text()).toContain('房间：数学自习室')
  expect(wrapper.text()).toContain('隐私中')
  expect(wrapper.text()).toContain('位置已隐藏')
})

it('主动进入只发一次，接管后原设备只读位置且不会停止个人计时', async () => {
  const study = useStudyRoomStore()
  const first = { id: 2, name: '数学共学', sharing: { revision: 'a'.repeat(32) } }
  const next = { id: 3, name: '英语共学' }
  mocks.presence.mockResolvedValueOnce({ positionEpoch: 0, currentRoom: null, roomId: null })
  mountPresence()
  await flushPromises()
  mocks.presence.mockResolvedValueOnce({
    positionEpoch: 1,
    positionAccepted: true,
    roomId: 2,
    currentRoom: { id: 2, name: first.name },
  })
  study.enter(first, 2)
  await flushPromises()
  const enter = mocks.presence.mock.calls.at(-1)[0]
  expect(enter).toMatchObject({
    position_action: 'enter',
    position_epoch: 0,
    sharing_revision: first.sharing.revision,
  })
  const mirror = { positionEpoch: 2, positionAccepted: false, roomId: null, currentRoom: next }
  mocks.presence.mockResolvedValue(mirror)
  window.dispatchEvent(new Event('yanshi:presence'))
  await flushPromises()
  const beat = mocks.presence.mock.calls.at(-1)[0]
  expect(beat).toMatchObject({ position_action: 'heartbeat', position_epoch: 1, room_id: 2 })
  expect(beat.position_seq).toBeGreaterThan(enter.position_seq)
  expect(beat).not.toHaveProperty('sharing_revision')
  expect(study.room).toBeNull()
  expect(study.mirror).toEqual(next)
  expect(mocks.timer.current.startedAt).toBe(1000)
  expect(sessionStorage.getItem('yanshi:co-study:2')).toBeNull()
  window.dispatchEvent(new Event('yanshi:presence'))
  await flushPromises()
  expect(mocks.presence.mock.calls.at(-1)[0]).toMatchObject({
    position_action: 'heartbeat',
    position_epoch: 2,
    room_id: null,
  })
  mocks.presence.mockResolvedValueOnce({
    positionEpoch: 3,
    positionAccepted: true,
    roomId: 2,
    currentRoom: { id: 2, name: first.name },
  })
  study.enter(first, 2)
  await flushPromises()
  expect(mocks.presence.mock.calls.at(-1)[0]).toMatchObject({
    position_action: 'enter',
    position_epoch: 2,
    room_id: 2,
  })
  expect(study.room.id).toBe(2)
  expect(study.mirror).toBeNull()
  mocks.presence.mockResolvedValueOnce({
    positionEpoch: 4,
    positionAccepted: true,
    roomId: null,
    currentRoom: null,
  })
  study.leave()
  await flushPromises()
  expect(mocks.presence.mock.calls.at(-1)[0]).toMatchObject({
    position_action: 'leave',
    position_epoch: 3,
    room_id: null,
  })
  expect(study.epoch).toBe(4)
  expect(study.room).toBeNull()
})

it('进入仍在途中就点击离开，携带刚确认的位置版本补报', async () => {
  const study = useStudyRoomStore()
  const target = { id: 2, name: '数学共学', sharing: { revision: 'b'.repeat(32) } }
  study.enter(target, 2)
  let finish
  mocks.presence.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  mountPresence()
  await flushPromises()
  study.leave()
  await nextTick()
  mocks.presence.mockResolvedValueOnce({
    positionEpoch: 2,
    positionAccepted: true,
    roomId: null,
    currentRoom: null,
  })
  finish({ positionEpoch: 1, positionAccepted: true, roomId: 2, currentRoom: target })
  await flushPromises()
  expect(mocks.presence.mock.calls.at(-1)[0]).toMatchObject({
    position_action: 'leave',
    position_epoch: 1,
  })
  expect(study.room).toBeNull()
  expect(study.epoch).toBe(2)
})

it.each([2, 3])('旧登录的心跳不阻塞或覆盖用户 %i 的新登录', async (id) => {
  const study = useStudyRoomStore()
  const target = { id: 7, name: '原房间' }
  study.enter(target, 2)
  const old = Promise.withResolvers()
  const fresh = Promise.withResolvers()
  mocks.presence.mockReturnValueOnce(old.promise).mockReturnValueOnce(fresh.promise)
  mountPresence()
  await flushPromises()
  mocks.auth.sessionGeneration = 1
  mocks.auth.user = { id }
  await flushPromises()
  expect(study.room).toBeNull()
  expect(mocks.presence).toHaveBeenCalledTimes(2)
  expect(mocks.presence.mock.calls[1][0]).toMatchObject({
    position_action: 'heartbeat',
    room_id: null,
    position_epoch: 0,
  })

  old.resolve({ positionEpoch: 91, positionAccepted: true, roomId: 7, currentRoom: target })
  await flushPromises()
  expect(study.epoch).toBe(0)
  study.enter({ id: 8, name: '新房间' }, id)
  await flushPromises()
  expect(mocks.presence).toHaveBeenCalledTimes(2)
  fresh.resolve({ positionEpoch: 3, roomId: null })
  await flushPromises()
  expect(mocks.presence.mock.calls[2][0]).toMatchObject({
    position_action: 'enter',
    room_id: 8,
  })
  expect(study.room?.id).toBe(8)
})

it('换号等待本地计时和科目就绪，旧请求限流不能推迟新登录的心跳', async () => {
  vi.useFakeTimers()
  const old = Promise.withResolvers()
  mocks.presence.mockReturnValueOnce(old.promise)
  mountPresence()
  mocks.auth.activatingAccount = true
  mocks.auth.user = { id: 3 }
  mocks.auth.sessionGeneration = 1
  await nextTick()
  window.dispatchEvent(new Event('yanshi:presence'))
  expect(mocks.presence).toHaveBeenCalledTimes(1)
  mocks.timer.current = null
  mocks.auth.activatingAccount = false
  await flushPromises()
  expect(mocks.presence).toHaveBeenCalledTimes(2)
  expect(mocks.presence.mock.calls[1][0]).toMatchObject({ status: 'idle', subject_name: '' })
  old.reject({ status: 429 })
  await flushPromises()
  await vi.advanceTimersByTimeAsync(10000)
  expect(mocks.presence).toHaveBeenCalledTimes(3)
})
