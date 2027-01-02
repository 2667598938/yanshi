// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { aiPlatform } from '../src/api/aiPlatform'
vi.mock('../src/api/aiPlatform', () => ({ aiPlatform: { creditAvailability: vi.fn() } }))
const available = {
  balance: { available: 42, reserved: 0 },
  can_spend: true,
  can_buy_credits: true,
  models: [{ model_id: 'test', credit_quotable: true }],
}
import VipView from '../src/views/VipView.vue'
import { commerceApi, marketingApi, vipApi } from '../src/api'

const { push, toast } = vi.hoisted(() => ({ push: vi.fn(), toast: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1 }, setUser: vi.fn() }),
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/api', () => ({
  vipApi: { status: vi.fn(async () => ({})), plans: vi.fn() },
  marketingApi: {
    coupons: vi.fn(async () => [
      { id: 5, kind: 'discount', code: 'OURS', status: 'active', value: { percent_off: 20 } },
    ]),
  },
  commerceApi: {
    products: vi.fn(),
    quote: vi.fn(),
    createOrder: vi.fn(),
    createManualOrder: vi.fn(),
  },
}))
const product = {
  kind: 'token',
  title: '月末加油包',
  sku: 'pack',
  token_units: 2000,
  token_valid_days: 30,
  price_cny: '12.00',
}
const confirmation = {
  coupon_code: 'OURS',
  price_cents: 1200,
  discount_cents: 240,
  amount_cents: 960,
  payment_mode: 'sandbox',
  version: 1,
  product_id: 7,
}
async function open() {
  const w = mount(VipView, { global: { stubs: { CampaignStrip: true, OperationContacts: true } } })
  await flushPromises()
  return w
}
beforeEach(() => {
  vi.clearAllMocks()
  aiPlatform.creditAvailability.mockResolvedValue(available)
  window.history.replaceState({ selectedCouponId: 5 }, '')
  commerceApi.products.mockResolvedValue({ items: [product], purchasable: true })
  commerceApi.quote.mockResolvedValue({ product, confirmation })
})
it('正常空目录不复活旧套餐', async () => {
  commerceApi.products.mockResolvedValue({ items: [], manual_purchasable: true })
  const w = await open()
  expect(w.text()).toContain('暂无在售商品')
  expect(w.find('.buy-btn').exists()).toBe(false)
  expect(vipApi.plans).not.toHaveBeenCalled()
})
it('选券后先看实付，网络中断重试原单', async () => {
  const w = await open()
  expect(w.text()).toContain('2000 点 AI 额度')
  await w.get('.buy-btn').trigger('click')
  await flushPromises()
  expect(commerceApi.quote).toHaveBeenCalledWith('pack', 'OURS')
  expect(w.text()).toContain('¥9.60')
  expect(commerceApi.createOrder).not.toHaveBeenCalled()
  commerceApi.createOrder
    .mockRejectedValueOnce(new Error('network'))
    .mockResolvedValueOnce({ order_no: 'O1' })
  await w.get('.review-actions .btn-primary').trigger('click')
  await flushPromises()
  expect(w.text()).toContain('重试原订单')
  await w.get('.review-actions .btn-primary').trigger('click')
  await flushPromises()
  const [a, b] = commerceApi.createOrder.mock.calls
  expect(a).toEqual(['pack', expect.any(String), 'OURS', confirmation])
  expect(b).toEqual(a)
  expect(push).toHaveBeenCalledWith('/orders/O1')
})
it('人工购买条件变更后必须重新查看，不能静默换价', async () => {
  commerceApi.quote.mockResolvedValue({
    product,
    confirmation: { ...confirmation, payment_mode: 'manual' },
  })
  const w = await open()
  await w.get('.buy-btn').trigger('click')
  await flushPromises()
  commerceApi.createManualOrder.mockRejectedValueOnce({ status: 409, message: '商品已变化' })
  await w.get('.review-actions .btn-primary').trigger('click')
  await flushPromises()
  expect(toast).toHaveBeenCalledWith('商品已变化')
  expect(w.find('.review').exists()).toBe(false)
  expect(push).not.toHaveBeenCalled()
  expect(commerceApi.products).toHaveBeenCalledTimes(2)
})

it('购买额度包在商品和确认单均说明不随会员到期', async () => {
  const pack = { ...product, token_valid_days: null }
  commerceApi.products.mockResolvedValue({ items: [pack], purchasable: true })
  commerceApi.quote.mockResolvedValue({ product: pack, confirmation })
  const w = await open()
  expect(w.get('.benefit-row').text()).toContain('无固定到期日')
  await w.get('.buy-btn').trigger('click')
  await flushPromises()
  expect(w.get('.review').text()).toContain('会员到期后仍可用')
  expect(w.text()).not.toContain('null 天')
})

it.each(['manual', 'wechat'])(
  '确认 %s 后刷新仍用原提交编号和原报价，未自动再次下单',
  async (mode) => {
    const terms = { ...confirmation, payment_mode: mode }
    commerceApi.quote.mockResolvedValue({ product, confirmation: terms })
    const submit = mode === 'manual' ? commerceApi.createManualOrder : commerceApi.createOrder
    submit.mockRejectedValueOnce({ status: 408 }).mockResolvedValueOnce({ order_no: 'SAME' })
    const first = await open()
    await first.get('.buy-btn').trigger('click')
    await flushPromises()
    await first.get('.review-actions .btn-primary').trigger('click')
    await flushPromises()
    first.unmount()
    expect(JSON.stringify(window.history.state)).not.toContain('OURS')
    marketingApi.coupons.mockResolvedValueOnce([
      { id: 5, kind: 'discount', code: 'OURS', status: 'locked' },
    ])
    const restored = await open()
    expect(restored.get('.review').text()).toContain('重试原订单')
    expect(restored.get('.review').text()).toContain('¥9.60')
    expect(submit).toHaveBeenCalledOnce()
    await restored.get('.review-actions .btn-primary').trigger('click')
    await flushPromises()
    expect(submit.mock.calls[1]).toEqual(submit.mock.calls[0])
    expect(push).toHaveBeenCalledWith(mode === 'manual' ? '/manual-orders/SAME' : '/orders/SAME')
    expect(window.history.state.pendingCheckout).toBeNull()
    restored.unmount()
  },
)

it('切换账号后不恢复其他用户的确认单', async () => {
  window.history.replaceState(
    {
      pendingCheckout: { owner: 2, key: 'secret-key', terms: confirmation, product },
    },
    '',
  )
  const w = await open()
  expect(w.find('.review').exists()).toBe(false)
  expect(window.history.state.pendingCheckout).toBeNull()
  w.unmount()
})

it('券列表中断时不能将原单改成无券新单', async () => {
  window.history.replaceState(
    {
      pendingCheckout: { owner: 1, key: 'previous', terms: confirmation, product, couponId: 5 },
    },
    '',
  )
  marketingApi.coupons.mockRejectedValueOnce(new Error('offline'))
  const w = await open()
  expect(w.get('.review').text()).toContain('上次提交结果待核实')
  expect(w.find('.buy-btn').exists()).toBe(false)
  await w.get('.review-actions .btn-ghost').trigger('click')
  await flushPromises()
  expect(w.get('.review').text()).toContain('重试原订单')
  expect(commerceApi.createOrder).not.toHaveBeenCalled()
  w.unmount()
})
it('额度购买关闭时仅停用额度包，保留会员下单入口', async () => {
  commerceApi.products.mockResolvedValue({
    items: [product, { ...product, kind: 'vip', days: 30, sku: 'vip' }],
    purchasable: true,
  })
  aiPlatform.creditAvailability.mockResolvedValue({
    ...available,
    can_buy_credits: false,
    purchase_reason: 'budget_paused',
  })
  const w = await open()
  expect(w.text()).toContain('服务预算已暂停')
  expect(w.findAll('.buy-btn')).toHaveLength(1)
  expect(commerceApi.quote).not.toHaveBeenCalled()
})
it('确认下单前重检额度购买条件，失联不创建订单', async () => {
  const w = await open()
  await w.get('.buy-btn').trigger('click')
  await flushPromises()
  aiPlatform.creditAvailability.mockRejectedValueOnce(new Error())
  await w.get('.review-actions .btn-primary').trigger('click')
  await flushPromises()
  expect(w.text()).toContain('无法核实额度购买条件')
  expect(commerceApi.createOrder).not.toHaveBeenCalled()
})
