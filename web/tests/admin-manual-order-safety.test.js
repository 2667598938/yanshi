// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { adminCommerceApi } from '../src/api'
import AdminManualOrdersView from '../src/views/AdminManualOrdersView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { orderNo: 'TEST' }, query: {} }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  adminApi: { members: async () => [] },
  adminCommerceApi: {
    manualOrders: async () => [],
    manualOrder: vi.fn(),
    transitionManual: vi.fn(),
    products: async () => [],
  },
}))

let wrapper
afterEach(() => {
  wrapper?.unmount()
  vi.clearAllMocks()
})
async function open(status, extra = {}) {
  const order = { order_no: 'TEST', status, product: { title: '测试月卡' }, ...extra }
  adminCommerceApi.manualOrder.mockResolvedValue(order)
  wrapper = mount(AdminManualOrdersView)
  await flushPromises()
  return order
}
const buttons = () => wrapper.findAll('.detail .actions button').map((b) => b.text())

it('零元人工单确认后立即移除驳回和关闭，保留履约', async () => {
  const order = await open('awaiting_review', {
    source: 'manual',
    amount_cents: 0,
    currency: 'CNY',
  })
  expect(buttons()).toEqual(['确认已收款', '驳回', '关闭'])
  adminCommerceApi.transitionManual.mockResolvedValueOnce({ ...order, status: 'confirmed' })
  await wrapper.get('.detail .actions .primary').trigger('click')
  await flushPromises()
  expect(buttons()).toEqual(['开通/发放'])
  expect(wrapper.get('.detail .actions .primary').element.disabled).toBe(false)
  expect(wrapper.get('.detail').text()).toContain('不能直接驳回或关闭')
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith('TEST', 'confirm', '')
})

it.each(['rejected', 'closed', 'cancelled', 'refunding', 'refunded'])(
  '状态 %s 不能绕过原处置流程再次关闭',
  async (status) => {
    await open(status)
    expect(buttons()).toEqual([])
  },
)

it.each(['awaiting_contact', 'awaiting_payment'])('未收款的 %s 仍可关闭', async (status) => {
  await open(status)
  expect(buttons()).toEqual(['确认已收款', '关闭'])
})

it('历史数据已有确认时间时不显示直接驳回或关闭', async () => {
  await open('awaiting_review', { confirmed_at: '2026-01-01T00:00:00Z' })
  expect(buttons()).not.toContain('驳回')
  expect(buttons()).not.toContain('关闭')
})

it('已履约的普通人工订单保留退款入口', async () => {
  await open('fulfilled', { source: 'manual' })
  expect(buttons()).toEqual(['退款并收回'])
})

it('另一窗口已收款，旧页面关闭被拒后重读详情且不自动重试', async () => {
  const order = await open('awaiting_payment')
  adminCommerceApi.transitionManual.mockRejectedValueOnce({ status: 409, message: '已确认收款' })
  adminCommerceApi.manualOrder.mockResolvedValueOnce({ ...order, status: 'confirmed' })
  await wrapper.get('.detail .actions .ghost').trigger('click')
  await flushPromises()
  expect(buttons()).toEqual(['开通/发放'])
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith('TEST', 'close', '')
})
