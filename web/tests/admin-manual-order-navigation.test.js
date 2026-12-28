// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { adminCommerceApi } from '../src/api'
import { routes } from '../src/router'

vi.mock('../src/api', () => ({
  adminApi: { members: async () => [] },
  adminCommerceApi: {
    manualOrders: vi.fn(),
    manualOrder: vi.fn(),
    products: vi.fn(async () => []),
    transitionManual: vi.fn(),
    giftManual: vi.fn(),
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
