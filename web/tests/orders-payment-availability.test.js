// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { commerceApi } from '../src/api'
import OrdersView from '../src/views/OrdersView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { orderNo: 'TEST-PENDING' } }),
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  commerceApi: { products: vi.fn(), order: vi.fn(), pay: vi.fn(), sandboxPay: vi.fn() },
}))

const order = {
  order_no: 'TEST-PENDING',
  amount_cents: 1900,
  payment_status: 'pending',
  status: 'pending',
  product: { kind: 'membership', title: '会员套餐', days: 30 },
}

beforeEach(() => {
  vi.resetAllMocks()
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

it.each([
  ['wechat', false],
  ['alipay', true],
])('原支付结果不明或已换渠道时只允许刷新 (%s)', async (provider, resume) => {
  commerceApi.products.mockResolvedValue({ payment_mode: 'wechat', purchasable: true })
  commerceApi.order.mockResolvedValue({
    ...order,
    payment_status: 'processing',
    payments: [{ provider, status: 'pending', resume_available: resume }],
  })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.pay-card').text()).toContain('刷新支付状态')
  expect(wrapper.get('.pay-card').text()).toContain('切勿再次付款')
  expect(wrapper.find('.pay-card .primary').exists()).toBe(false)
  expect(wrapper.text()).toContain('联系订单客服')
  wrapper.unmount()
})
it('已过期优惠不能继续支付', async () => {
  commerceApi.products.mockResolvedValue({ payment_mode: 'sandbox', purchasable: true })
  commerceApi.order.mockResolvedValue({ ...order, coupon_expired: true })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.pay-card').text()).toContain('优惠已失效')
  expect(wrapper.get('.pay-card').text()).toContain('取消订单')
  expect(wrapper.find('.pay-card .primary').exists()).toBe(false)
  wrapper.unmount()
})

it.each([
  [null, '无固定到期日'],
  [21, '有效期 21 天'],
  [undefined, '有效期 365 天'],
])('订单按创建时的额度期限展示 (%s)', async (days, text) => {
  commerceApi.products.mockResolvedValue({ payment_mode: 'sandbox', purchasable: true })
  commerceApi.order.mockResolvedValue({
    ...order,
    product: { kind: 'token', title: '学习包', token_units: 500, token_valid_days: days },
  })
  const wrapper = mount(OrdersView)
  await flushPromises()
  expect(wrapper.get('.order-card').text()).toContain(text)
  wrapper.unmount()
})

it('查看已冻结的原单时提示过期后退款失败不会恢复余额', async () => {
  commerceApi.products.mockResolvedValue({ payment_mode: 'sandbox', purchasable: true })
  commerceApi.order.mockResolvedValue({
    ...order,
    status: 'fulfilled',
    payment_status: 'paid',
    product: { kind: 'token', title: '旧购额度', token_units: 10000, token_valid_days: 365 },
    refunds: [
      {
        refund_no: 'RF1',
        status: 'processing',
        benefit_units: 3000,
        held_units: 3000,
        amount_cents: 300,
        credit: { expires_at: '2024-05-31T23:10:00Z', expired: true },
      },
    ],
  })
  const wrapper = mount(OrdersView)
  await flushPromises()
  const text = wrapper.get('.refund-item').text()
  expect(text).toContain('退款中')
  expect(text).toContain('已过期')
  expect(text).toContain('过期额度不会退回')
  expect(text).toContain('3000')
  wrapper.unmount()
})
