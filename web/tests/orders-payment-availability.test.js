// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { commerceApi } from '../src/api'
import OrdersView from '../src/features/commerce/pages/OrdersView.vue'

const route = reactive({ params: { orderNo: 'TEST-PENDING' } })
vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  commerceApi: {
    products: vi.fn(),
    order: vi.fn(),
    pay: vi.fn(),
    sandboxPay: vi.fn(),
    refund: vi.fn(),
  },
}))

const order = {
  order_no: 'TEST-PENDING',
  amount_cents: 1900,
  payment_status: 'pending',
  status: 'pending',
  product: { kind: 'membership', title: '会员套餐', days: 30 },
}

beforeEach(() => {
  route.params.orderNo = order.order_no
  vi.resetAllMocks()
  commerceApi.products.mockResolvedValue({ payment_mode: 'disabled', purchasable: false })
  commerceApi.order.mockResolvedValue(order)
})

it.each([
  ['wechat', '微信支付暂未开放', '打开微信支付'],
  ['alipay', '支付宝支付暂未开放', '前往支付宝支付'],
])('待支付订单按购买配置关闭 %s 入口', async (mode, notice, label) => {
  commerceApi.products.mockResolvedValue({ payment_mode: mode, purchasable: false })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.status').text()).toBe('待支付')
  expect(wrapper.get('.pay-card').text()).toContain(notice)
  expect(wrapper.findAll('button').some((button) => button.text() === label)).toBe(false)
  expect(commerceApi.pay).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('渠道配置读取失败仍可查看订单，重试确认后开放沙箱入口', async () => {
  commerceApi.products
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ payment_mode: 'sandbox', purchasable: true })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.order-card').text()).toContain(order.order_no)
  expect(wrapper.get('.pay-card').text()).toContain('暂时无法确认支付渠道')
  expect(wrapper.find('.pay-card .primary').exists()).toBe(false)
  const retry = wrapper.findAll('button').find((button) => button.text() === '刷新支付状态')
  await retry.trigger('click')
  await flushPromises()
  expect(wrapper.get('.pay-card .primary').text()).toBe('沙箱模拟支付')
  wrapper.unmount()
})

const partial = {
  ...order,
  status: 'partially_refunded',
  payment_status: 'paid',
  refunded_cents: 500,
}

it.each([
  ['review', '历史退款记录需要核对'],
  ['pending', '已有退款申请'],
])('退款记录 %s 时保留原单，关闭重复入口', async (state, notice) => {
  commerceApi.order.mockResolvedValue({ ...partial, refund_quote: { state, amount_cents: null } })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.text()).toContain(notice)
  expect(wrapper.find('textarea').exists()).toBe(false)
  wrapper.unmount()
})

it('明确展示部分退款后的可申请上限，按所见金额提交一次', async () => {
  commerceApi.order
    .mockResolvedValueOnce({ ...partial, refund_quote: { state: 'available', amount_cents: 1400 } })
    .mockResolvedValueOnce({ ...partial, refund_quote: { state: 'pending', amount_cents: null } })
  commerceApi.refund.mockResolvedValue({ refund_no: 'first' })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.pay-card').text()).toContain('¥14.00')
  await wrapper.get('textarea').setValue('原单申请')
  await wrapper.get('.pay-card button').trigger('click')
  await flushPromises()
  expect(commerceApi.refund).toHaveBeenCalledWith(order.order_no, '原单申请', 1400)
  expect(wrapper.find('textarea').exists()).toBe(false)
  wrapper.unmount()
})

it('切换订单后旧支付响应不会继续支付另一单', async () => {
  let complete
  commerceApi.products.mockResolvedValue({ payment_mode: 'sandbox', purchasable: true })
  commerceApi.pay.mockReturnValue(new Promise((resolve) => (complete = resolve)))
  commerceApi.order.mockImplementation(async (number) => ({ ...order, order_no: number }))
  const wrapper = mount(OrdersView)
  await flushPromises()
  await wrapper.get('.pay-card .primary').trigger('click')
  route.params.orderNo = 'NEXT'
  await flushPromises()
  complete({})
  await flushPromises()
  expect(commerceApi.sandboxPay).not.toHaveBeenCalled()
  expect(wrapper.get('.order-card').text()).toContain('NEXT')
  wrapper.unmount()
})

it('申请回读失败时不沿用旧金额，刷新后才允许继续', async () => {
  commerceApi.order
    .mockResolvedValueOnce({ ...partial, refund_quote: { state: 'available', amount_cents: 1400 } })
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ ...partial, refund_quote: { state: 'pending', amount_cents: null } })
  commerceApi.refund.mockRejectedValueOnce(new Error('timeout'))
  const wrapper = mount(OrdersView)
  await flushPromises()
  await wrapper.get('textarea').setValue('核对原单')
  await wrapper.get('.pay-card button').trigger('click')
  await flushPromises()
  expect(wrapper.find('textarea').exists()).toBe(false)
  await wrapper.get('.pay-card button').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('已有退款申请')
  expect(commerceApi.refund).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})
