// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import RoomView from '../src/views/RoomView.vue'
import { roomApi } from '../src/api'
import { toastState } from '../src/composables/useToast'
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
  roomApi.get.mockReset()
  roomApi.updateSharing.mockReset()
  askConfirm.mockResolvedValue(false)
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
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
    until: new Date(Date.now() + 86400000).toISOString(),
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
    .mockResolvedValueOnce(
      snapshot({
        revision: 'old',
        fields: ['subject'],
        until: new Date(Date.now() + 60000).toISOString(),
      }),
    )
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

function timedSnapshot(remaining, ttl = remaining) {
  return snapshot(
    {
      revision: 'live',
      fields: ['history', 'ranking'],
      history_from: '2026-01-01',
      history_to: '2026-01-02',
      until: new Date(Date.now() + remaining).toISOString(),
      remaining_ms: remaining,
    },
    {
      sharing_ttl_ms: ttl,
      members: [
        {
          user_id: 2,
          nickname: '自己',
          today_sec: 300,
          history: { from: '2026-01-01', to: '2026-01-02', sec: 600 },
        },
        {
          user_id: 3,
          nickname: '同伴',
          today_sec: 120,
          online: true,
          presence: {
            status: 'focusing',
            subject_name: '数学',
            task_title: '到期前的任务',
            focus_sec: 120,
          },
        },
      ],
      ranking: { today: [{ user_id: 3, sec: 60 }] },
    },
  )
}

async function openRoom() {
  wrapper = mount(RoomView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
}

it('前台到期不等轮询，移除授权历史、勾选和排行，保留本人统计与基本状态', async () => {
  roomApi.get.mockResolvedValueOnce(timedSnapshot(2200)).mockReturnValue(new Promise(() => {}))
  await openRoom()
  await wrapper.findAll('.room-secondary-tabs button')[1].trigger('click')
  expect(wrapper.find('.rank-row').exists()).toBe(true)
  expect(wrapper.get('.seat-card.me').text()).toContain('2026-01-01')
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(2)
  await vi.advanceTimersByTimeAsync(2200)
  expect(wrapper.find('.rank-row').exists()).toBe(false)
  expect(wrapper.get('.seat-card.me').text()).not.toContain('2026-01-01')
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
  expect(wrapper.find('input[type="date"]').exists()).toBe(false)
  expect(wrapper.get('.sharing-options').text()).not.toMatch(/当前授权到|2 项额外授权/)
  expect(wrapper.find('.sharing-options form').exists()).toBe(false)
  expect(wrapper.get('.seat-card.filled').text()).toContain('专注中')
  expect(wrapper.get('.seat-card.filled').text()).not.toContain('到期前的任务')
  expect(wrapper.get('.room-stat').text()).toContain('5m')
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
  expect(roomApi.updateSharing).not.toHaveBeenCalled()
})

it('独立计算本人授权期限，同伴先到期不清空仍有效的编辑，长期授权不溢出', async () => {
  const duration = 365 * 86400000
  roomApi.get.mockResolvedValueOnce(timedSnapshot(duration, 1000))
  await openRoom()
  await wrapper.get('input[value="today"]').setValue(true)
  await vi.advanceTimersByTimeAsync(1200)
  expect(wrapper.text()).not.toContain('到期前的任务')
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(3)
  expect(wrapper.get('.seat-card.me').text()).toContain('2026-01-01')
})

it('切回前台不等后台定时器或挂起请求，旧失败不能覆盖新授权', async () => {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const stale = Promise.withResolvers()
  const fresh = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(7500))
    .mockReturnValueOnce(stale.promise)
    .mockReturnValueOnce(fresh.promise)
  await openRoom()
  await vi.advanceTimersByTimeAsync(5000)
  visibility.mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(wrapper.text()).not.toContain('到期前的任务')
  vi.setSystemTime(Date.now() + 4000)
  visibility.mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(roomApi.get).toHaveBeenCalledTimes(3)
  expect(wrapper.text()).not.toContain('2026-01-01')
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
  fresh.resolve(
    snapshot({
      revision: 'renewed',
      fields: ['week'],
      until: new Date(Date.now() + 50000).toISOString(),
      remaining_ms: 50000,
    }),
  )
  await flushPromises()
  expect(wrapper.get('input[value="week"]').element.checked).toBe(true)
  stale.reject({ status: 403, message: '旧权限' })
  await flushPromises()
  expect(roomApi.preview).not.toHaveBeenCalled()
  expect(wrapper.get('input[value="week"]').element.checked).toBe(true)
  expect(wrapper.text()).not.toContain('到期前的任务')
})

it('从页面缓存恢复时，在新快照到达前不显示旧字段', async () => {
  roomApi.get.mockResolvedValueOnce(timedSnapshot(8000)).mockReturnValue(new Promise(() => {}))
  await openRoom()
  expect(wrapper.text()).toContain('到期前的任务')
  vi.setSystemTime(Date.now() + 9000)
  window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }))
  await flushPromises()
  expect(wrapper.text()).not.toMatch(/到期前的任务|2026-01-01|当前授权到/)
  expect(roomApi.get).toHaveBeenCalledTimes(2)
})

it('慢响应跨过本人授权期限，即使本机时钟回拨也不能重新显示', async () => {
  const response = Promise.withResolvers()
  roomApi.get.mockReturnValueOnce(response.promise)
  const data = timedSnapshot(1000)
  await openRoom()
  await vi.advanceTimersByTimeAsync(1100)
  vi.setSystemTime(Date.now() - 10000)
  response.resolve(data)
  await flushPromises()
  expect(wrapper.text()).not.toMatch(/到期前的任务|2026-01-01|当前授权到/)
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
})

it.each([null, -1, '15000', undefined])('共享时限 %s 不能让额外字段永久留在页面', async (ttl) => {
  const data = timedSnapshot(30000)
  data.sharing_ttl_ms = ttl
  roomApi.get.mockResolvedValueOnce(data)
  await openRoom()
  expect(wrapper.get('.seat-card.filled').text()).not.toContain('到期前的任务')
  expect(wrapper.get('.seat-card.filled').text()).toContain('专注中')
})

it('轮询断网立即去掉同伴明细，本人授权仍按时到期，恢复后只用最新版本', async () => {
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(6500))
    .mockRejectedValueOnce(new Error('离线'))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [], until: null }))
  await openRoom()
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.text()).toContain('同步失败')
  expect(wrapper.text()).not.toContain('到期前的任务')
  expect(wrapper.get('.seat-card.me').text()).toContain('2026-01-01')
  await vi.advanceTimersByTimeAsync(1500)
  expect(wrapper.text()).not.toMatch(/2026-01-01|当前授权到/)
  expect(wrapper.find('.sharing-options form').exists()).toBe(false)
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
  await vi.advanceTimersByTimeAsync(3500)
  expect(wrapper.find('.sharing-options form').exists()).toBe(true)
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
  expect(roomApi.updateSharing).not.toHaveBeenCalled()
})

it('组装响应时授权刚好到期，不展示成员列表里残留的本人历史', async () => {
  const data = timedSnapshot(0)
  data.room.sharing = { revision: 'expired', fields: [], until: null }
  roomApi.get.mockResolvedValueOnce(data)
  await openRoom()
  expect(wrapper.get('.seat-card.me').text()).not.toContain('2026-01-01')
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
})

it('初次请求挂起后从页面缓存恢复，离线仍可重试，旧响应不能覆盖重试结果', async () => {
  const stale = Promise.withResolvers()
  roomApi.get
    .mockReturnValueOnce(stale.promise)
    .mockRejectedValueOnce(new Error('离线'))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [] }))
  await openRoom()
  window.dispatchEvent(new Event('pagehide'))
  await vi.advanceTimersByTimeAsync(10000)
  expect(roomApi.get).toHaveBeenCalledTimes(1)
  window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }))
  await flushPromises()
  await wrapper.get('.load-error button').trigger('click')
  await flushPromises()
  expect(roomApi.get).toHaveBeenCalledTimes(3)
  stale.resolve(timedSnapshot(5000))
  await flushPromises()
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(wrapper.text()).not.toContain('到期前的任务')
})

it.each(['撤销成功', '保存成功', '版本冲突'])(
  '%s 时旧轮询不能阻塞刷新或恢复旧共享和草稿',
  async (outcome) => {
    const old = timedSnapshot(60000)
    old.ranking.today.unshift({ user_id: 2, sec: 120 })
    const poll = Promise.withResolvers()
    const fresh = Promise.withResolvers()
    roomApi.get
      .mockResolvedValueOnce(old)
      .mockReturnValueOnce(poll.promise)
      .mockReturnValueOnce(fresh.promise)
    if (outcome === '版本冲突') roomApi.updateSharing.mockRejectedValueOnce({ status: 409 })
    else roomApi.updateSharing.mockResolvedValueOnce({ revision: 'saved', fields: [] })
    await openRoom()
    await wrapper.findAll('.room-secondary-tabs button')[1].trigger('click')
    expect(wrapper.findAll('.rank-row')).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(5000)
    await wrapper.get('input[value="today"]').setValue(true)
    if (outcome === '撤销成功')
      await wrapper.get('.sharing-options button[type="button"]').trigger('click')
    else await wrapper.get('.sharing-options form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.seat-card.me').text()).not.toContain('2026-01-01')
    expect(wrapper.find('.sharing-options form').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('当前授权到')
    expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
    expect(wrapper.findAll('.rank-row')).toHaveLength(1)
    expect(wrapper.get('.rank-row').text()).toContain('同伴')
    expect(wrapper.text()).toContain('到期前的任务')
    expect(roomApi.get).toHaveBeenCalledTimes(3)
    fresh.resolve(snapshot({ revision: 'new', fields: [], until: null }))
    await flushPromises()
    expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
    await wrapper.get('input[value="subject"]').setValue(true)
    poll.resolve(old)
    await flushPromises()
    expect(wrapper.get('input[value="subject"]').element.checked).toBe(true)
    expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(1)
    expect(wrapper.text()).not.toMatch(/到期前的任务|2026-01-01|当前授权到/)
    expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
    expect(roomApi.get).toHaveBeenCalledTimes(3)
  },
)

it('旧保存被拒后若重读断网，先收起失效表单，手动重试只读取新版本', async () => {
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(60000))
    .mockRejectedValueOnce(new Error('断网'))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [] }))
  roomApi.updateSharing.mockRejectedValueOnce({ status: 409, message: '共享设置已改变' })
  await openRoom()
  await wrapper.get('.sharing-options form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('同步失败')
  expect(wrapper.text()).not.toMatch(/2026-01-01|当前授权到/)
  expect(wrapper.find('.sharing-options form').exists()).toBe(false)
  await wrapper.get('.sync-bar button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(0)
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
})

it.each([200, 409])('另一端撤销已被轮询确认，迟到的保存结果 %i 不能影响新编辑', async (status) => {
  const write = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(60000))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [] }))
  roomApi.updateSharing.mockReturnValueOnce(write.promise)
  await openRoom()
  await wrapper.get('.sharing-options form').trigger('submit')
  await vi.advanceTimersByTimeAsync(5000)
  await wrapper.get('input[value="subject"]').setValue(true)
  if (status === 409) write.reject({ status })
  else write.resolve({ revision: 'saved', fields: ['history'] })
  await flushPromises()
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
  expect(wrapper.get('input[value="subject"]').element.checked).toBe(true)
  expect(wrapper.text()).not.toMatch(/2026-01-01|当前授权到/)
})

it('输入校验未通过时保留当前编辑，允许修正后手动提交', async () => {
  roomApi.get.mockResolvedValueOnce(timedSnapshot(60000))
  roomApi.updateSharing.mockRejectedValueOnce({ status: 400, message: '日期范围无效' })
  await openRoom()
  await wrapper.get('input[value="today"]').setValue(true)
  await wrapper.get('.sharing-options form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('input[value="today"]').element.checked).toBe(true)
  expect(wrapper.get('.sharing-options button[type="submit"]').element.disabled).toBe(false)
  expect(roomApi.get).toHaveBeenCalledTimes(1)
})

it('后台收到撤销结果也移除旧版本，切回后才重读，不能用旧版本进入共学', async () => {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const write = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(60000))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [] }))
  roomApi.updateSharing.mockReturnValueOnce(write.promise)
  await openRoom()
  await wrapper.get('.sharing-options button[type="button"]').trigger('click')
  visibility.mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  write.resolve({ revision: 'saved', fields: [] })
  await flushPromises()
  expect(wrapper.text()).not.toContain('2026-01-01')
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(true)
  expect(roomApi.get).toHaveBeenCalledTimes(1)
  visibility.mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(false)
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(roomApi.get).toHaveBeenCalledTimes(2)
})

it('授权变更后的新读取失败时，迟到的旧请求不能撤下重试入口', async () => {
  const oldPoll = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(60000))
    .mockReturnValueOnce(oldPoll.promise)
    .mockRejectedValueOnce(new Error('断网'))
    .mockResolvedValueOnce(snapshot({ revision: 'fresh', fields: [] }))
  roomApi.updateSharing.mockResolvedValueOnce({ revision: 'saved', fields: [] })
  await openRoom()
  await vi.advanceTimersByTimeAsync(5000)
  await wrapper.get('.sharing-options button[type="button"]').trigger('click')
  await flushPromises()
  oldPoll.reject({ status: 403, message: '旧响应' })
  await flushPromises()
  expect(roomApi.preview).not.toHaveBeenCalled()
  expect(wrapper.get('.sync-bar').text()).toContain('断网')
  await wrapper.get('.sync-bar button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
})

it('断网即清理同伴明细和排行，重连不等旧轮询，旧响应不能恢复可见范围', async () => {
  const old = timedSnapshot(60000)
  old.room.online_count = 2
  const poll = Promise.withResolvers()
  const fresh = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(old)
    .mockReturnValueOnce(poll.promise)
    .mockReturnValueOnce(fresh.promise)
  await openRoom()
  await wrapper.findAll('.room-secondary-tabs button')[1].trigger('click')
  await wrapper.get('input[value="week"]').setValue(true)
  await vi.advanceTimersByTimeAsync(5000)
  window.dispatchEvent(new Event('offline'))
  await flushPromises()
  expect(wrapper.text()).not.toContain('到期前的任务')
  expect(wrapper.find('.rank-row').exists()).toBe(false)
  expect(wrapper.get('.seat-card.filled .seat-state').text()).toBe('待确认')
  expect(wrapper.find('.state-dot.live').exists()).toBe(false)
  expect(wrapper.get('.room-stat .rs-num').text()).toBe('待确认')
  expect(wrapper.get('.seat-card.me .seat-min').text()).toBe('5m')
  expect(wrapper.get('input[value="week"]').element.checked).toBe(true)
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(true)
  window.dispatchEvent(new Event('online'))
  expect(roomApi.get).toHaveBeenCalledTimes(3)
  poll.resolve(old)
  await flushPromises()
  expect(wrapper.text()).not.toContain('到期前的任务')
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(true)
  fresh.resolve(snapshot({ revision: 'revoked', fields: [] }))
  await flushPromises()
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(false)
  expect(wrapper.find('.sync-bar').exists()).toBe(false)
  expect(roomApi.updateSharing).not.toHaveBeenCalled()
})

it('断网期间仍可离开共学，后台重连等到前台才更新，卸载后不再发请求', async () => {
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  roomApi.get.mockResolvedValue(timedSnapshot(60000))
  await openRoom()
  await wrapper.get('.visit-toggle').trigger('click')
  window.dispatchEvent(new Event('offline'))
  await flushPromises()
  expect(wrapper.get('.visit-toggle').text()).toBe('离开共学')
  await wrapper.get('.visit-toggle').trigger('click')
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(true)
  visibility.mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  window.dispatchEvent(new Event('online'))
  await vi.advanceTimersByTimeAsync(6000)
  expect(roomApi.get).toHaveBeenCalledTimes(1)
  visibility.mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(roomApi.get).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.visit-toggle').element.disabled).toBe(false)
  wrapper.unmount()
  wrapper = null
  window.dispatchEvent(new Event('offline'))
  window.dispatchEvent(new Event('online'))
  expect(roomApi.get).toHaveBeenCalledTimes(2)
})

it.each([new TypeError('Failed to fetch'), { status: 504 }, { status: 200 }])(
  '撤销回执不确定时先收起旧设置，重读失败不宣称已撤销，也不重发 %o',
  async (error) => {
    const stale = Promise.withResolvers()
    roomApi.get
      .mockResolvedValueOnce(timedSnapshot(60000))
      .mockReturnValueOnce(stale.promise)
      .mockRejectedValueOnce(new Error('重读失败'))
      .mockResolvedValueOnce(snapshot({ revision: 'next', fields: [] }))
    roomApi.updateSharing.mockRejectedValueOnce(error)
    await openRoom()
    await vi.advanceTimersByTimeAsync(5000)
    await wrapper.get('.sharing-options button[type="button"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('.sharing-options form').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/2026-01-01|设置已更改|已撤销/)
    expect(toastState.list.at(-1)?.msg).toContain('无法确认保存结果')
    expect(wrapper.get('.sharing-options').text()).toContain('确认')
    expect(wrapper.get('.sync-bar').text()).toContain('重读失败')
    stale.resolve(timedSnapshot(60000))
    await flushPromises()
    expect(wrapper.text()).not.toContain('2026-01-01')
    await wrapper.get('.sync-bar button').trigger('click')
    await flushPromises()
    expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
    expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
  },
)

it.each([401, 403, 404])('保存返回 %i 时立刻撤下成员资料，不等刷新成功', async (status) => {
  const stale = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(timedSnapshot(60000))
    .mockReturnValueOnce(stale.promise)
    .mockRejectedValueOnce(new Error('暂时无法读取'))
  roomApi.updateSharing.mockRejectedValueOnce({ status })
  await openRoom()
  await vi.advanceTimersByTimeAsync(5000)
  await wrapper.get('.sharing-options form').trigger('submit')
  await flushPromises()
  expect(wrapper.find('.seat-card').exists()).toBe(false)
  expect(wrapper.find('.sharing-options').exists()).toBe(false)
  expect(wrapper.get('.load-error').text()).toContain('暂时无法读取')
  stale.resolve(timedSnapshot(60000))
  await flushPromises()
  expect(wrapper.text()).not.toMatch(/同伴|2026-01-01/)
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
})

it('预览短暂断网不丢申请草稿，恢复后只刷新预览', async () => {
  const preview = {
    room: { id: 7, name: '公开房间', visibility: 'public' },
    joined: false,
    join_required: true,
  }
  roomApi.get.mockResolvedValueOnce(preview)
  roomApi.preview
    .mockResolvedValueOnce(preview)
    .mockRejectedValueOnce(new Error('暂时不可达'))
    .mockResolvedValueOnce(preview)
  await openRoom()
  await wrapper.get('textarea').setValue('一起学习')
  await vi.advanceTimersByTimeAsync(10000)
  expect(wrapper.get('.sync-bar').text()).toContain('暂时不可达')
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(wrapper.get('textarea').element.value).toBe('一起学习')
  expect(wrapper.find('.sync-bar').exists()).toBe(false)
  expect(roomApi.get).toHaveBeenCalledTimes(1)
  expect(roomApi.preview).toHaveBeenCalledTimes(3)
  expect(roomApi.apply).not.toHaveBeenCalled()
})

it('撤销请求未到达服务端时重新展示实际授权，用户可主动再撤销', async () => {
  const old = timedSnapshot(60000)
  roomApi.get
    .mockResolvedValueOnce(old)
    .mockResolvedValueOnce(old)
    .mockResolvedValueOnce(snapshot({ revision: 'new', fields: [] }))
  roomApi.updateSharing
    .mockRejectedValueOnce(new TypeError('Failed to fetch'))
    .mockResolvedValueOnce({})
  await openRoom()
  const revoke = () => wrapper.get('.sharing-options button[type="button"]').trigger('click')
  await revoke()
  await flushPromises()
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(1)
  expect(wrapper.findAll('.sharing-options input:checked')).toHaveLength(2)
  expect(wrapper.get('.seat-card.me').text()).toContain('2026-01-01')
  await revoke()
  await flushPromises()
  expect(roomApi.updateSharing).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.sharing-options summary').text()).toContain('仅状态')
})

it('漏掉重连通知时靠轮询恢复，重试中的超时不能把旧人数当成当前值', async () => {
  const old = timedSnapshot(60000)
  old.room.online_count = 2
  const retry = Promise.withResolvers()
  roomApi.get
    .mockResolvedValueOnce(old)
    .mockReturnValueOnce(retry.promise)
    .mockResolvedValueOnce(old)
  await openRoom()
  window.dispatchEvent(new Event('offline'))
  await flushPromises()
  await wrapper.get('.sync-bar button').trigger('click')
  expect(wrapper.get('.room-stat .rs-num').text()).toBe('待确认')
  expect(wrapper.get('.sync-bar button').element.disabled).toBe(true)
  retry.reject(new DOMException('aborted', 'AbortError'))
  await flushPromises()
  expect(wrapper.get('.sync-bar').text()).toContain('同步超时')
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.get('.room-stat .rs-num').text()).toBe('2')
  expect(wrapper.get('.seat-card.filled .seat-state').text()).toContain('专注中')
  expect(wrapper.find('.sync-bar').exists()).toBe(false)
})
