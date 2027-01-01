// @vitest-environment happy-dom
import { useAuthStore } from '../src/stores/auth'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { adminCockpitApi, adminCommerceApi } from '../src/api'
import { routes } from '../src/router'

vi.mock('../src/api', () => ({
  adminCockpitApi: { get: vi.fn() },
  adminApi: { members: async () => [{ id: 42, nickname: '测试用户' }] },
  adminCommerceApi: {
    manualOrders: vi.fn(),
    manualOrder: vi.fn(),
    products: vi.fn(async () => []),
    transitionManual: vi.fn(),
    giftManual: vi.fn(),
    giftReceipt: vi.fn(),
  },
}))
const base = '/admin/manual-orders'
const orders = ['A', 'B'].map((order_no) => ({
  order_no,
  status: 'awaiting_contact',
  product: { title: '测试月卡' },
  amount_cents: 1900,
}))
let view
async function open(path) {
  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)
  view = mount(RouterView, { global: { plugins: [router] } })
  await flushPromises()
  return router
}
beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  vi.stubGlobal('navigator', { locks: { request: async (name, options, run) => run({ name }) } })
  useAuthStore().user = { id: 7, role: 'admin' }
  adminCommerceApi.giftReceipt.mockRejectedValue({
    status: 404,
    code: 40401,
    message: '赠送回执不存在',
  })
  adminCommerceApi.manualOrders.mockResolvedValue(orders)
  adminCommerceApi.manualOrder.mockImplementation(async (id) =>
    orders.find((row) => row.order_no === id),
  )
})
afterEach(() => {
  view?.unmount()
  vi.clearAllMocks()
})

it('驾驶舱详情链接、筛选、刷新和历史导航使用同一订单号', async () => {
  const router = await open(base + '/A')
  expect(router.currentRoute.value.meta.requiresAdmin).toBe(true)
  expect(view.get('.detail-head strong').text()).toBe('A')
  await view.get('.toolbar select').setValue('awaiting_contact')
  await flushPromises()
  await view.findAll('.table .row')[1].trigger('click')
  await flushPromises()
  const savedUrl = router.currentRoute.value.fullPath
  expect(savedUrl).toBe(base + '/B?status=awaiting_contact')
  expect(view.get('.detail-head strong').text()).toBe('B')
  router.back()
  await vi.waitFor(() => expect(view.get('.detail-head strong').text()).toBe('A'))
  router.forward()
  await vi.waitFor(() => expect(view.get('.detail-head strong').text()).toBe('B'))
  view.unmount()
  await open(savedUrl)
  expect(view.get('.detail-head strong').text()).toBe('B')
  expect(view.get('.toolbar select').element.value).toBe('awaiting_contact')
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
  expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
})

it('慢到的 A 详情不能替换当前 B，返回列表时收起操作面板', async () => {
  let finishA
  adminCommerceApi.manualOrder.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finishA = resolve
      }),
  )
  const router = await open(base + '/A')
  expect(view.find('.detail').exists()).toBe(false)
  await view.findAll('.table .row')[1].trigger('click')
  await flushPromises()
  expect(view.get('.detail-head strong').text()).toBe('B')
  finishA(orders[0])
  await flushPromises()
  expect(view.get('.detail-head strong').text()).toBe('B')
  await router.push(base)
  await flushPromises()
  expect(view.find('.detail').exists()).toBe(false)
})

it('后台赠送显示赠送期限，已下单的购买包仍按快照展示', async () => {
  const product = {
    sku: 'credits',
    title: '学习包',
    kind: 'token',
    active: true,
    token_units: 500,
    token_valid_days: null,
  }
  adminCommerceApi.products.mockResolvedValueOnce([{ ...product, gift_valid_days: 7 }])
  adminCommerceApi.manualOrder.mockResolvedValueOnce({ ...orders[0], product })
  await open(base + '/A')
  expect(view.get('.gift-card').text()).toContain('赠送有效期 7 天')
  expect(view.get('.detail').text()).toContain('无固定到期日')
})

it('赠送时绑定所见商品版本，期限变更后先刷新供重新确认', async () => {
  const product = {
    sku: 'gift',
    kind: 'token',
    title: '阅读',
    active: true,
    token_units: 100,
    token_valid_days: null,
    gift_valid_days: 7,
    version: 2,
  }
  adminCommerceApi.products
    .mockResolvedValueOnce([product])
    .mockResolvedValueOnce([{ ...product, version: 3, gift_valid_days: 3 }])
  adminCommerceApi.giftManual.mockRejectedValueOnce({ status: 409, message: '商品已更新' })
  await open(base)
  const selects = view.findAll('.gift-form select')
  await selects[0].setValue('42')
  await selects[1].setValue('gift')
  expect(view.get('.gift-card').text()).toContain('自发放起有效 7 天')
  await view.get('.gift-form button').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.giftManual).toHaveBeenCalledTimes(1)
  expect(adminCommerceApi.giftManual).toHaveBeenCalledWith(
    expect.objectContaining({ user_id: 42, sku: 'gift', expected_version: 2 }),
  )
  const body = adminCommerceApi.giftManual.mock.calls[0][0]
  expect(view.find('.gift-form select').exists()).toBe(false)
  expect(adminCommerceApi.products).toHaveBeenCalledTimes(2)
  adminCommerceApi.products.mockResolvedValue([{ ...product, version: 3, gift_valid_days: 3 }])
  adminCommerceApi.giftReceipt.mockResolvedValueOnce({
    ...body,
    order_no: 'S-1',
    status: 'fulfilled',
  })
  await view.get('.gift-form button').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.giftReceipt).toHaveBeenLastCalledWith(body.request_id, 42)
  expect(view.get('.gift-card').text()).toContain('赠送有效期 3 天')
  expect(view.findAll('.gift-form select')[1].element.value).toBe('')
})

async function chooseGift() {
  adminCommerceApi.products.mockResolvedValue([
    { sku: 'month', version: 3, kind: 'vip', active: true, title: '月卡' },
  ])
  await open(base)
  const selects = view.findAll('.gift-form select')
  await selects[0].setValue('42')
  await selects[1].setValue('month')
  return view.get('.gift-form button')
}
it.each([{ status: 404, code: 40401, message: '资源不存在' }, new Error('离线'), { status: 403 }])(
  '无法确认赠送回读能力时禁止写入 %j',
  async (e) => {
    const button = await chooseGift()
    adminCommerceApi.giftReceipt.mockRejectedValueOnce(e)
    await button.trigger('click')
    await flushPromises()
    expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
  },
)
it('重复点击、回执失联、刷新与换号均不重新发放', async () => {
  const button = await chooseGift()
  adminCommerceApi.giftManual.mockRejectedValueOnce(new Error('断线'))
  await Promise.all([button.trigger('click'), button.trigger('click')])
  await flushPromises()
  const body = adminCommerceApi.giftManual.mock.calls[0][0]
  expect(body).toMatchObject({
    user_id: 42,
    sku: 'month',
    expected_version: 3,
    request_id: expect.stringMatching(/^[a-f0-9-]{36}$/),
  })
  expect(localStorage.getItem('yanshi:pending-gift:7')).not.toContain('管理员赠送')
  view.unmount()
  await open(base)
  expect(view.get('.gift-card').text()).toContain('查询原赠送回执')
  const auth = useAuthStore()
  auth.user = { id: 8, role: 'admin' }
  await flushPromises()
  expect(view.get('.gift-card').text()).not.toContain('查询原赠送回执')
  auth.user = { id: 7, role: 'admin' }
  await flushPromises()
  const row = { ...body, order_no: 'S-1', status: 'fulfilled' }
  adminCommerceApi.giftReceipt
    .mockResolvedValueOnce({ ...row, user_id: 99 })
    .mockResolvedValueOnce(row)
  await view.get('.gift-form button').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('无法核实')
  await view.get('.gift-form button').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('原赠送订单 S-1')
  expect(adminCommerceApi.giftReceipt).toHaveBeenLastCalledWith(body.request_id, 42)
  expect(adminCommerceApi.giftManual).toHaveBeenCalledTimes(1)
  expect(localStorage.getItem('yanshi:pending-gift:7')).toBeNull()
})

it.each([400, 403, 404, 409, 422, 503])(
  '赠送返回 %i 且回执不明时只允许按原授权核对',
  async (status) => {
    const button = await chooseGift()
    adminCommerceApi.giftManual.mockRejectedValueOnce({ status })
    await button.trigger('click')
    await flushPromises()
    const { request_id } = adminCommerceApi.giftManual.mock.calls[0][0]
    const slot = 'yanshi:pending-gift:7'
    expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(request_id)
    expect(view.get('.gift-card').text()).toContain('无法核实')
    expect(view.text()).not.toContain('已人工核实未发放')
    view.unmount()
    await open(base)
    for (const error of [{ status: 403 }, { status: 409 }, new Error('离线')]) {
      adminCommerceApi.giftReceipt.mockRejectedValueOnce(error)
      await view.get('.gift-form button').trigger('click')
      await flushPromises()
      expect(view.findAll('.gift-form button')).toHaveLength(1)
      expect(view.find('.gift-form select').exists()).toBe(false)
      expect(adminCommerceApi.giftReceipt).toHaveBeenLastCalledWith(request_id, 42)
      expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(request_id)
    }
    expect(adminCommerceApi.giftManual).toHaveBeenCalledTimes(1)
  },
)

it('核对赠送能力期间切换管理员时中止原授权', async () => {
  const btn = await chooseGift()
  let finish
  adminCommerceApi.giftReceipt.mockImplementationOnce(
    () =>
      new Promise((_, reject) => {
        finish = reject
      }),
  )
  await btn.trigger('click')
  useAuthStore().user = { id: 8, role: 'admin' }
  finish({ status: 404, code: 40401, message: '赠送回执不存在' })
  await flushPromises()
  expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
  expect(localStorage.getItem('yanshi:pending-gift:8')).toBeNull()
})

afterEach(() => vi.unstubAllGlobals())

it('旧表单遇到其他标签页的待核赠送，只回查原键', async () => {
  const button = await chooseGift()
  const key = crypto.randomUUID()
  const slot = 'yanshi:pending-gift:7'
  localStorage.setItem(slot, JSON.stringify({ user_id: 42, sku: 'month', request_id: key }))
  await button.trigger('click')
  await flushPromises()
  expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
  expect(view.text()).toContain('查询原赠送回执')
  await view.get('.gift-form button').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.giftReceipt).toHaveBeenLastCalledWith(key, 42)
  expect(JSON.parse(localStorage.getItem(slot)).request_id).toBe(key)
})
it.each(['unsupported', 'busy'])('无法独占赠送授权时不发送 %s', async (mode) => {
  const button = await chooseGift()
  vi.stubGlobal(
    'navigator',
    mode === 'busy' ? { locks: { request: async (name, options, run) => run(null) } } : {},
  )
  await button.trigger('click')
  await flushPromises()
  expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
  expect(localStorage.getItem('yanshi:pending-gift:7')).toBeNull()
})

function cockpit(extra = {}) {
  return {
    queues: {
      manual: { awaiting_contact: 1, awaiting_payment: 2, awaiting_review: 0, ...extra },
      support: { open: 0, processing: 0, waiting_user: 0 },
      marketing: {},
      notices: {},
      help: {},
    },
    commerce: {},
    activity: [],
  }
}

it('驾驶舱计入已收款待履约，可筛选到该单并保留筛选进入详情', async () => {
  adminCockpitApi.get.mockResolvedValue(cockpit({ confirmed: 1, oldest_minutes: 17 }))
  const paid = { ...orders[0], status: 'confirmed' }
  adminCommerceApi.manualOrders.mockResolvedValue([paid])
  adminCommerceApi.manualOrder.mockResolvedValue(paid)
  const router = await open('/admin/cockpit')
  expect(view.get('.queue strong').text()).toBe('4')
  expect(view.get('.queue').text()).toContain('最久 17 分钟')
  const link = view.get('.confirmed-orders')
  expect(link.text()).toContain('其中 1 单已收款待履约')
  await link.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe(base + '?status=confirmed')
  expect(adminCommerceApi.manualOrders).toHaveBeenCalledWith('confirmed')
  expect(view.get('.toolbar select').element.value).toBe('confirmed')
  await view.get('.table .row').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe(base + '/A?status=confirmed')
  expect(view.get('.detail-head strong').text()).toBe('A')
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
  expect(adminCommerceApi.giftManual).not.toHaveBeenCalled()
})

it('履约后刷新移除待履约入口，兼容旧接口且保留全部订单入口', async () => {
  adminCockpitApi.get
    .mockResolvedValueOnce(cockpit({ confirmed: 2 }))
    .mockResolvedValueOnce(cockpit({ confirmed: 0 }))
    .mockResolvedValueOnce(cockpit())
  const router = await open('/admin/cockpit')
  expect(view.get('.queue strong').text()).toBe('5')
  for (let i = 0; i < 2; i++) {
    await view.get('.nav button:last-child').trigger('click')
    await flushPromises()
    expect(view.get('.queue strong').text()).toBe('3')
    expect(view.find('.confirmed-orders').exists()).toBe(false)
  }
  await view.get('.queue').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe(base)
})

it('待履约详情返回驾驶舱时重新读取队列，不保留已履约订单的计数', async () => {
  adminCockpitApi.get
    .mockResolvedValueOnce(cockpit({ confirmed: 1 }))
    .mockResolvedValueOnce(cockpit({ confirmed: 0 }))
  const paid = { ...orders[0], status: 'confirmed' }
  adminCommerceApi.manualOrders.mockResolvedValue([paid])
  adminCommerceApi.manualOrder.mockResolvedValue(paid)
  const router = await open('/admin/cockpit')
  await view.get('.confirmed-orders').trigger('click')
  await flushPromises()
  await view.get('.table .row').trigger('click')
  await flushPromises()
  router.back()
  await flushPromises()
  expect(view.get('.toolbar select').element.value).toBe('confirmed')
  router.back()
  await flushPromises()
  expect(view.get('.queue strong').text()).toBe('3')
  expect(view.find('.confirmed-orders').exists()).toBe(false)
  expect(adminCockpitApi.get).toHaveBeenCalledTimes(2)
})
