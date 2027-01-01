// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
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
    manualOrders: vi.fn(async () => []),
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
  const order = reactive({ order_no: 'TEST', status, product: { title: '测试月卡' }, ...extra })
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

const token = { title: '测试额度', kind: 'token', token_units: 100 }
const membership = { title: '测试月卡', kind: 'membership' }

it('已履约的人工额度单仍能提交一次旧退款', async () => {
  const order = await open('fulfilled', { source: 'manual', product: token })
  expect(buttons()).toEqual(['退款并收回'])
  adminCommerceApi.transitionManual.mockResolvedValueOnce({ ...order, status: 'refunded' })
  await wrapper.get('.detail textarea').setValue(' 核对额度 ')
  await wrapper.get('.actions .danger').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith(
    'TEST',
    'refund',
    '核对额度',
  )
  expect(wrapper.get('.detail-head').text()).toContain('已退款')
  expect(buttons()).toEqual([])
})

it.each([
  ['人工会员', 'manual', membership],
  ['商品类型缺失', 'manual', { title: '测试额度' }],
  ['未知商品', 'manual', { kind: 'unknown' }],
  ['来源缺失', undefined, token],
  ['其他来源', 'unknown', token],
])('%s 仅供查询，提示对账并防止重复退款', async (_, source, product) => {
  await open('fulfilled', { source, product })
  expect(buttons()).toEqual([])
  expect(wrapper.find('.detail textarea').exists()).toBe(false)
  expect(wrapper.get('.detail [role="status"]').text()).toMatch(/原.*凭证.*人工对账.*勿再次转账/)
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
})

it('快照缺失仍可通过列表和详情定位订单，未知来源不显示为人工', async () => {
  adminCommerceApi.manualOrders.mockResolvedValueOnce([{ order_no: 'TEST', product: null }])
  await open('fulfilled', { source: 'manual', product: null })
  expect(wrapper.get('.row').text()).toContain('来源待核对')
  expect(wrapper.get('.detail-head strong').text()).toBe('TEST')
  expect(wrapper.get('.detail').text()).toContain('商品信息待核对')
  expect(wrapper.get('.detail [role="status"]').text()).toContain('勿再次转账')
  expect(buttons()).toEqual([])
})

it.each([token, membership])('已履约的赠送 $kind 单不能按营业收入退款', async (product) => {
  await open('fulfilled', { source: 'gift', product })
  expect(wrapper.get('.detail [role="status"]').text()).toContain('赠送订单不能退款')
  expect(buttons()).toEqual([])
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
})

it.each([{ product: membership }, { source: 'gift' }, { status: 'refunded' }])(
  '详情已变更为 %o 时，即使旧退款按钮尚未卸载也不能发送',
  async (change) => {
    const order = await open('fulfilled', { source: 'manual', product: token })
    const staleButton = wrapper.get('.actions .danger')
    Object.assign(order, change)
    await staleButton.trigger('click')
    await flushPromises()
    expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
    expect(buttons()).toEqual([])
  },
)

it('额度单退款冲突只回读列表和详情，若变成会员则锁定旧入口', async () => {
  const order = await open('fulfilled', { source: 'manual', product: token })
  adminCommerceApi.transitionManual.mockRejectedValueOnce({ status: 409, message: '请人工对账' })
  adminCommerceApi.manualOrder.mockResolvedValueOnce({ ...order, product: membership })
  await wrapper.get('.actions .danger').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith('TEST', 'refund', '')
  expect(adminCommerceApi.manualOrder).toHaveBeenCalledTimes(2)
  expect(adminCommerceApi.manualOrders).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.detail [role="status"]').text()).toContain('勿再次转账')
  expect(buttons()).toEqual([])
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
