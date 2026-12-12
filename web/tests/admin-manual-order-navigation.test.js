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
    products: async () => [],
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

function fulfilled(order_no) {
  return {
    order_no,
    status: 'fulfilled',
    source: 'manual',
    amount_cents: 1900,
    product: { kind: 'membership', title: '月卡' },
  }
}
it('人工会员退款显式确认；待核保留已履约且不出现重复操作', async () => {
  const reason = '本单会员期限已结束，已登记待核。未修改会员权益或现金账。'
  adminCommerceApi.manualOrder.mockResolvedValueOnce(fulfilled('A'))
  adminCommerceApi.transitionManual.mockRejectedValueOnce(
    Object.assign(new Error(reason), { code: 40976, data: { membership_refund_review: reason } }),
  )
  adminCommerceApi.manualOrders.mockResolvedValue([
    { ...fulfilled('A'), membership_refund_review: reason },
  ])
  await open(base + '/A')
  await view.get('.actions .danger').trigger('click')
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
  expect(view.get('.refund-review').text()).toContain('不会转账')
  await view.get('.actions .ghost').trigger('click')
  expect(view.find('.refund-review').exists()).toBe(false)
  await view.get('.actions .danger').trigger('click')
  await view.get('.actions .danger').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith('A', 'refund', '')
  expect(view.get('.refund-review').text()).toBe(reason)
  expect(view.get('.row em').text()).toContain('退款待核')
  expect(view.get('.detail-head em').text()).toBe('已履约')
  expect(view.find('.actions .danger').exists()).toBe(false)
})
it('切换订单丢弃上笔确认，迟到的待核结果不能写入下一笔', async () => {
  const reason = '原单待核'
  let fail
  adminCommerceApi.manualOrder.mockImplementation(async (id) => fulfilled(id))
  adminCommerceApi.transitionManual.mockImplementationOnce(
    () =>
      new Promise((_, reject) => {
        fail = reject
      }),
  )
  const router = await open(base + '/A')
  await view.get('.actions .danger').trigger('click')
  await view.get('.actions .danger').trigger('click')
  await router.push(base + '/B')
  await flushPromises()
  fail(
    Object.assign(new Error(reason), { code: 40976, data: { membership_refund_review: reason } }),
  )
  await flushPromises()
  expect(view.get('.detail-head strong').text()).toBe('B')
  expect(view.find('.refund-review').exists()).toBe(false)
  expect(view.get('.actions .danger').text()).toBe('核对会员退款')
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledTimes(1)
})

it('优惠失效时不误报收款成功；确认后归属待核不允许发放', async () => {
  adminCommerceApi.manualOrder.mockResolvedValueOnce({
    ...orders[0],
    status: 'awaiting_review',
    discount_cents: 380,
  })
  adminCommerceApi.transitionManual.mockRejectedValueOnce(
    Object.assign(new Error('待核'), { code: 40977, data: { discount_review: '待核' } }),
  )
  const router = await open(base + '/A')
  await view.get('.actions .primary').trigger('click')
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('不要重复收款')
  expect(view.find('.actions .primary').exists()).toBe(false)
  expect(view.get('.detail-head em').text()).toBe('待审核')
  adminCommerceApi.manualOrder.mockResolvedValueOnce({
    ...orders[1],
    status: 'confirmed',
    discount_cents: 380,
    discount_review: '待核',
  })
  await router.push(base + '/B')
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('优惠待核')
  expect(view.find('.actions button').exists()).toBe(false)
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledTimes(1)
})
