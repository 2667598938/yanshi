// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import RoomView from '../src/views/RoomView.vue'
import { roomApi } from '../src/api'
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '7' }, name: 'room-detail' }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), back: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  roomApi: {
    get: vi.fn(),
    preview: vi.fn(),
    join: vi.fn(),
    apply: vi.fn(),
    confirmSharing: vi.fn(),
    updateSharing: vi.fn(),
    applies: vi.fn(),
  },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 2 }, isAdmin: true }) }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => ({ current: null }) }))
const askConfirm = vi.hoisted(() => vi.fn())
vi.mock('../src/composables/useConfirm', () => ({ askConfirm }))
vi.mock('../src/stores/subjects', () => ({ useSubjectsStore: () => ({ byId: {} }) }))
let wrapper
beforeEach(() => {
  vi.useFakeTimers()
  vi.clearAllMocks()
  askConfirm.mockResolvedValue(false)
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})
it('旧成员先看到共享说明，取消不提交，确认后重新拉取房间状态', async () => {
  roomApi.get.mockResolvedValue({
    room: { id: 7, name: '旧好友房', my_role: 'member', capacity: 0, sharing_confirmed: false },
    joined: true,
    members: [],
    messages: [],
  })
  roomApi.confirmSharing.mockResolvedValue({})
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('旧房间需要重新确认共享')
  expect(wrapper.text()).toContain('不限人数')
  const button = wrapper.findAll('button').find((b) => b.text() === '了解并开启本房间共享')
  await button.trigger('click')
  expect(roomApi.confirmSharing).not.toHaveBeenCalled()
  askConfirm.mockResolvedValue(true)
  await button.trigger('click')
  await flushPromises()
  expect(roomApi.confirmSharing).toHaveBeenCalledExactlyOnceWith(7)
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  expect(wrapper.findAll('button').some((b) => b.text() === '房间管理')).toBe(false)
})
it('公开预览也走申请，取消共享确认不会提交申请', async () => {
  roomApi.get.mockRejectedValue({ status: 403 })
  roomApi.preview.mockResolvedValue({
    room: { id: 7, name: '公开房间', visibility: 'public', capacity: 0 },
    joined: false,
    join_required: true,
    apply: null,
  })
  roomApi.apply.mockResolvedValue({})
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('凭邀请或审批加入')
  const button = wrapper.findAll('button').find((b) => b.text() === '提交入房申请')
  await button.trigger('click')
  expect(roomApi.apply).not.toHaveBeenCalled()
  askConfirm.mockResolvedValue(true)
  await button.trigger('click')
  await flushPromises()
  expect(roomApi.apply).toHaveBeenCalledExactlyOnceWith(7, '', true)
})

function snapshot(sharing, extra = {}) {
  return {
    room: { id: 7, capacity: 4, my_role: 'member', sharing_confirmed: true, sharing },
    joined: true,
    members: [],
    messages: [],
    ...extra,
  }
}

it('按房保存历史区间和有效期，撤销不受未完成编辑影响', async () => {
  const initial = snapshot({ revision: 'a', fields: [] })
  const granted = snapshot({
    revision: 'b',
    fields: ['history', 'ranking'],
    history_from: '2026-02-01',
    history_to: '2026-02-07',
    until: '2027-01-02T12:00:00Z',
  })
  roomApi.get
    .mockResolvedValueOnce(initial)
    .mockResolvedValueOnce(granted)
    .mockResolvedValue(initial)
  roomApi.updateSharing.mockResolvedValue({})
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  await wrapper.get('input[value="history"]').setValue(true)
  await wrapper.get('input[value="ranking"]').setValue(true)
  const dates = wrapper.findAll('input[type="date"]')
  await dates[0].setValue('2026-02-01')
  await dates[1].setValue('2026-02-07')
  await wrapper.get('.sharing-options input[type="number"]').setValue(3)
  await wrapper.get('.sharing-options form').trigger('submit')
  await flushPromises()
  expect(roomApi.updateSharing).toHaveBeenCalledExactlyOnceWith(7, {
    revision: 'a',
    fields: ['history', 'ranking'],
    days: 3,
    history_from: '2026-02-01',
    history_to: '2026-02-07',
  })
  expect(wrapper.get('.sharing-options summary').text()).toContain('2 项额外授权')
  await wrapper.get('.sharing-options input[type="number"]').setValue('')
  await wrapper.get('.sharing-options button[type="button"]').trigger('click')
  await flushPromises()
  expect(roomApi.updateSharing).toHaveBeenLastCalledWith(7, { revision: 'b', fields: [], days: 1 })
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(wrapper.find('input[type="date"]').exists()).toBe(false)
})

it('另一端已撤销时刷新表单，不重试旧字段', async () => {
  roomApi.get
    .mockResolvedValueOnce(snapshot({ revision: 'old', fields: ['subject'] }))
    .mockResolvedValue(snapshot({ revision: 'new', fields: [] }))
  roomApi.updateSharing.mockRejectedValueOnce({ status: 409, message: '共享设置已改变' })
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  await wrapper.get('input[value="today"]').setValue(true)
  await wrapper.get('.sharing-options form').trigger('submit')
  await flushPromises()
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
})

it('网络迟滞时按授权剩余时间清除其他成员的额外字段和排行，保留本人统计', async () => {
  const data = snapshot(null, {
    members: [
      { user_id: 2, nickname: '自己', today_sec: 300 },
      {
        user_id: 3,
        nickname: '研友',
        today_sec: 180,
        week_sec: 300,
        streak: 2,
        history: { from: '2026-02-01', to: '2026-02-07', sec: 120 },
        online: true,
        presence: {
          status: 'focusing',
          subject_name: '数学',
          task_title: '错题复习',
          focus_sec: 60,
        },
      },
    ],
    ranking: { today: [{ user_id: 3, sec: 60 }] },
    sharing_ttl_ms: 3000,
  })
  let resolve
  roomApi.get.mockImplementationOnce(() => new Promise((done) => (resolve = done)))
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await vi.advanceTimersByTimeAsync(1000)
  resolve(data)
  await flushPromises()
  await wrapper.findAll('.room-secondary-tabs button')[1].trigger('click')
  expect(wrapper.get('.rank-row').text()).toContain('研友')
  expect(wrapper.get('.seat-card.filled').text()).toContain('错题复习')
  await vi.advanceTimersByTimeAsync(2000)
  expect(wrapper.find('.rank-row').exists()).toBe(false)
  const peer = wrapper.get('.seat-card.filled')
  expect(peer.text()).toContain('专注中')
  expect(peer.text()).not.toMatch(/数学|错题复习|本周|连续|2026-02|1m/)
  expect(peer.find('.seat-min').exists()).toBe(false)
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
})

it('切后台立即清除额外字段，回到前台在途旧响应不能恢复授权', async () => {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const old = snapshot(null, {
    members: [
      {
        user_id: 3,
        nickname: '研友',
        online: true,
        presence: { status: 'focusing', task_title: '旧任务标题' },
      },
    ],
    sharing_ttl_ms: 15000,
  })
  let releaseOld, releaseFresh
  roomApi.get
    .mockResolvedValueOnce(old)
    .mockImplementationOnce(() => new Promise((resolve) => (releaseOld = resolve)))
    .mockImplementationOnce(() => new Promise((resolve) => (releaseFresh = resolve)))
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  expect(wrapper.text()).toContain('旧任务标题')
  await vi.advanceTimersByTimeAsync(5000)
  visibility.mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧任务标题')
  visibility.mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange'))
  releaseOld(old)
  await flushPromises()
  expect(wrapper.text()).not.toContain('旧任务标题')
  releaseFresh(
    snapshot(null, {
      members: [{ user_id: 3, nickname: '研友', presence: { status: 'private' } }],
    }),
  )
  await flushPromises()
  expect(wrapper.text()).toContain('隐私中')
  expect(wrapper.text()).not.toContain('旧任务标题')
})
