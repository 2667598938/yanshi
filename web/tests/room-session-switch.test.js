// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useAuthStore } from '../src/stores/auth'
import { useStudyRoomStore } from '../src/stores/studyRoom'
import { askConfirm, confirmCancel, confirmOk, confirmState } from '../src/composables/useConfirm'
import { toast, toastState } from '../src/composables/useToast'
import { roomApi } from '../src/api'
import WorkspaceSection from '../src/components/WorkspaceSection.vue'
import ToastLayer from '../src/components/ToastLayer.vue'
import RoomsView from '../src/views/RoomsView.vue'
import RoomView from '../src/views/RoomView.vue'

vi.mock('../src/api', () => ({
  publicApi: { config: vi.fn().mockResolvedValue({ features: ['text_room'] }) },
  roomApi: {
    list: vi.fn().mockResolvedValue([]),
    get: vi.fn(),
    leave: vi.fn(),
    joinByCode: vi.fn(),
    newCode: vi.fn(),
    applies: vi.fn().mockResolvedValue({ items: [] }),
  },
}))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))

let auth, router, wrapper
const room = { id: 5, name: '晚自习', capacity: 20 }
function login(id) {
  auth.sessionGeneration++
  auth.user = { id }
}
beforeEach(() => {
  vi.clearAllMocks()
  auth = useAuthStore()
  login(1)
  roomApi.get.mockImplementation(async () => ({
    room: { ...room, my_role: auth.user.id === 1 ? 'owner' : 'member' },
    joined: true,
    members: [],
    messages: [],
  }))
})
afterEach(() => {
  wrapper?.unmount()
  while (confirmState.visible) confirmCancel()
  toastState.list.length = 0
})
async function open(path) {
  const meta = { workspace: 'companion', workspaceTab: 'rooms' }
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/rooms', meta, component: RoomsView },
      { path: '/rooms/:id', meta, component: RoomView },
      { path: '/:other', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    {
      components: { WorkspaceSection, ToastLayer },
      template: '<WorkspaceSection /><ToastLayer />',
    },
    { global: { plugins: [router], stubs: { BlobImage: true } } },
  )
  await flushPromises()
}
async function click(label) {
  await wrapper
    .findAll('button')
    .find((b) => b.text() === label)
    .trigger('click')
}
async function joinByCode() {
  await click('凭房间码进入')
  await wrapper.get('.code-input').setValue('123456')
  await click('加入')
}

it('原地址登录后销毁房间草稿、换码和排队确认，保留其他来源的确认', async () => {
  await open('/rooms/5')
  await wrapper.get('.msg-input input').setValue('不应共享的草稿')
  await wrapper.get('[aria-label="房间设置"]').trigger('click')
  await click('更换房间码')
  await click('更换房间码')
  expect(confirmState.message).toContain('更换房间码')
  const unrelated = askConfirm('独立确认')
  toast('新房间码：123456')
  login(2)
  await flushPromises()
  expect(confirmState.message).toBe('独立确认')
  confirmOk()
  expect(await unrelated).toBe(true)
  expect(confirmState.visible).toBe(false)
  expect(wrapper.find('.room-manage-sheet').exists()).toBe(false)
  expect(wrapper.get('.msg-input input').element.value).toBe('')
  expect(wrapper.text()).not.toContain('123456')
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  expect(roomApi.newCode).not.toHaveBeenCalled()
})

it('凭码加入刚确认就重登同账号，旧操作不能使用新登录提交', async () => {
  await open('/rooms')
  await joinByCode()
  expect(confirmState.visible).toBe(true)
  confirmOk()
  login(1)
  await flushPromises()
  expect(roomApi.joinByCode).not.toHaveBeenCalled()
  expect(wrapper.find('.code-input').exists()).toBe(false)
  expect(roomApi.list).toHaveBeenCalledTimes(2)
})

it('旧登录入房回执迟到，不能跳转、关闭新草稿或弹出提示', async () => {
  const receipt = Promise.withResolvers()
  roomApi.joinByCode.mockReturnValueOnce(receipt.promise)
  await open('/rooms')
  await joinByCode()
  confirmOk()
  await flushPromises()
  expect(roomApi.joinByCode).toHaveBeenCalledExactlyOnceWith('123456', true)
  login(2)
  await flushPromises()
  await click('凭房间码进入')
  await wrapper.get('.code-input').setValue('654321')
  receipt.resolve({ room })
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/rooms')
  expect(wrapper.get('.code-input').element.value).toBe('654321')
  expect(toastState.list).toHaveLength(0)
})

it('同一路由换号后，旧退出回执不能结束新登录在同一房间的共学', async () => {
  login(2)
  const receipt = Promise.withResolvers()
  roomApi.leave.mockReturnValueOnce(receipt.promise)
  await open('/rooms/5')
  await wrapper.get('[aria-label="房间设置"]').trigger('click')
  await click('退出房间并停止同步')
  confirmOk()
  await flushPromises()
  expect(roomApi.leave).toHaveBeenCalledWith(5)
  login(1)
  await flushPromises()
  const study = useStudyRoomStore()
  study.enter(room, 1)
  receipt.resolve()
  await flushPromises()
  expect(study.room).toEqual({ id: room.id, name: room.name })
  expect(study.intent.position_action).toBe('enter')
  expect(router.currentRoute.value.path).toBe('/rooms/5')
})

it('本地数据尚未就绪时卸载旧房间并移除排队中的共享确认', async () => {
  await open('/rooms')
  const prompt = askConfirm('正在进行的其他确认')
  await joinByCode()
  auth.activatingAccount = true
  login(2)
  await flushPromises()
  expect(wrapper.get('[role="status"]').text()).toContain('尚未就绪')
  expect(wrapper.find('.code-input').exists()).toBe(false)
  expect(roomApi.list).toHaveBeenCalledTimes(1)
  confirmOk()
  expect(await prompt).toBe(true)
  expect(confirmState.visible).toBe(false)
  auth.activatingAccount = false
  await flushPromises()
  expect(roomApi.list).toHaveBeenCalledTimes(2)
  expect(roomApi.joinByCode).not.toHaveBeenCalled()
})
