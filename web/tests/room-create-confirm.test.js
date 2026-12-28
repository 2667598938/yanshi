// 回归：自习室创建 / 凭码加入不再卡在原生 window.confirm() 上。
// 线上实测：私密/公开各试、刷新重试共 4 次点“创建并进入”均无反应、
// 无报错；输不存在的码 999999 点“加入”同样无任何提示。
// 根因：create()/joinByCode() 先过 `if (!confirm(ROOM_SHARING_NOTICE)) return`，
// 原生弹窗被抑制时 confirm 直接返回 false，请求根本没发出去
// （后端对不存在的码本就返回 404“房间码不存在”，前端 catch 本会 toast）。
// 修完：走应用内确认框 askConfirm；点确认才调 API，点取消不调，
// 后端错误透传为 toast；全程不调用 window.confirm。
// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach } from 'vitest'
import RoomsView from '../src/views/RoomsView.vue'
import { roomApi, publicApi } from '../src/api'
import { askConfirm } from '../src/composables/useConfirm'

const toast = vi.hoisted(() => vi.fn())

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/api', () => ({
  publicApi: { config: vi.fn().mockResolvedValue({ features: ['text_room', 'av_room'] }) },
  roomApi: { list: vi.fn().mockResolvedValue([]), create: vi.fn(), joinByCode: vi.fn() },
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/composables/useClipboard', () => ({
  useClipboard: () => ({ copy: vi.fn(), manualCopy: { value: null } }),
}))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn() }))

beforeEach(() => {
  vi.clearAllMocks()
  window.confirm = vi.fn(() => false)
  askConfirm.mockResolvedValue(true)
  publicApi.config.mockResolvedValue({ features: ['text_room', 'av_room'] })
  roomApi.list.mockResolvedValue([])
})

async function openCreateSheet(wrapper) {
  const btn = wrapper.findAll('button').find((b) => b.text().includes('创建自习室'))
  await btn.trigger('click')
  await flushPromises()
}

it('点“创建并进入”后经应用内确认框确认，调 roomApi.create 且不调用 window.confirm', async () => {
  roomApi.create.mockResolvedValue({ id: 9 })
  const wrapper = mount(RoomsView)
  await flushPromises()
  await openCreateSheet(wrapper)
  const nameInput = wrapper.find('input[placeholder="如：冲刺 408 小组"]')
  await nameInput.setValue('测试自习室')
  const createBtn = wrapper.findAll('button').find((b) => b.text().includes('创建并进入'))
  await createBtn.trigger('click')
  await flushPromises()
  expect(askConfirm).toHaveBeenCalled()
  expect(askConfirm.mock.calls[0][0]).toContain('错题、题图和解析图不会因加入房间而共享')
  expect(askConfirm.mock.calls[0][0]).not.toContain('互看任务、错题')
  expect(roomApi.create).toHaveBeenCalledWith(
    expect.objectContaining({
      name: '测试自习室',
      room_type: 'text_room',
      capacity: 50,
      accept_sharing: true,
    }),
  )
  expect(window.confirm).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('确认框点取消时不调 roomApi.create', async () => {
  askConfirm.mockResolvedValue(false)
  const wrapper = mount(RoomsView)
  await flushPromises()
  await openCreateSheet(wrapper)
  await wrapper.find('input[placeholder="如：冲刺 408 小组"]').setValue('测试自习室')
  const createBtn = wrapper.findAll('button').find((b) => b.text().includes('创建并进入'))
  await createBtn.trigger('click')
  await flushPromises()
  expect(roomApi.create).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('凭不存在的房间码加入：确认后调 API，后端 404 文案透传为 toast', async () => {
  roomApi.joinByCode.mockRejectedValue(new Error('房间码不存在'))
  const wrapper = mount(RoomsView)
  await flushPromises()
  const joinBtn = wrapper.findAll('button').find((b) => b.text().includes('凭房间码进入'))
  await joinBtn.trigger('click')
  await flushPromises()
  await wrapper.find('.code-input').setValue('999999')
  const submit = wrapper.findAll('button').find((b) => b.text().trim() === '加入')
  await submit.trigger('click')
  await flushPromises()
  expect(askConfirm).toHaveBeenCalled()
  expect(roomApi.joinByCode).toHaveBeenCalledWith('999999', true)
  expect(toast).toHaveBeenCalledWith('房间码不存在')
  expect(window.confirm).not.toHaveBeenCalled()
  wrapper.unmount()
})
