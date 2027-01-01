// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import { roomApi } from '../src/api'
import RoomsView from '../src/views/RoomsView.vue'
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/api', () => ({
  publicApi: { config: vi.fn().mockResolvedValue({ features: ['text_room', 'av_room'] }) },
  roomApi: {
    list: vi.fn().mockResolvedValue([
      { id: 1, name: '已经加入的私密房', visibility: 'private', joined: true, capacity: 50 },
      { id: 2, name: '公开研友房', visibility: 'public', joined: false, capacity: 50 },
      { id: 3, name: '他人的秘密房', visibility: 'private', joined: false, capacity: 50 },
    ]),
  },
}))
it('我的私密房可见，同时不将未加入的私密房放入公开列表', async () => {
  const wrapper = mount(RoomsView)
  await flushPromises()
  expect(wrapper.text()).toContain('我的房间')
  expect(wrapper.text()).toContain('已经加入的私密房')
  expect(wrapper.text()).toContain('公开房间')
  expect(wrapper.text()).toContain('公开研友房')
  expect(wrapper.text()).not.toContain('他人的秘密房')
  wrapper.unmount()
})

it('未部署的历史 SFU 房保留在列表，停用入口和邀请，Mesh 和文字房不受影响', async () => {
  const legacy = {
    name: '旧音视频房',
    room_type: 'av_room',
    media_mode: 'sfu',
    visibility: 'private',
    joined: true,
    capacity: 25,
  }
  roomApi.list.mockResolvedValueOnce([
    { ...legacy, id: 1, sfu_available: false, code: 'TEST01' },
    { ...legacy, id: 2 },
    { ...legacy, id: 3, sfu_available: 'false' },
    { ...legacy, id: 4, sfu_available: true },
    { ...legacy, id: 5, media_mode: 'mesh', capacity: 6, sfu_available: false },
    { ...legacy, id: 6, room_type: 'text_room', media_mode: '', capacity: 50 },
  ])
  const wrapper = mount(RoomsView)
  await flushPromises()
  const cards = wrapper.findAll('.room-card')
  expect(cards).toHaveLength(6)
  for (const card of cards.slice(0, 3)) {
    expect(card.element.disabled).toBe(true)
    expect(card.text()).toContain('SFU 未部署')
    expect(card.text()).not.toContain('凭码加入')
    expect(card.find('.rc-code').exists()).toBe(false)
  }
  for (const card of cards.slice(3)) {
    expect(card.element.disabled).toBe(false)
    expect(card.text()).not.toContain('未部署')
  }
  wrapper.unmount()
})
