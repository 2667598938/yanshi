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

it.each([
  ['人工额度', 'manual', token],
  ['数量缺失', 'manual', { kind: 'token' }],
  ['数量为零', 'manual', { ...token, token_units: 0 }],
  ['数量异常', 'manual', { ...token, token_units: 'invalid' }],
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

it.each([token, membership])('直接调用旧退款动作也不能提交 $kind 单', async (product) => {
  const order = await open('fulfilled', { source: 'manual', product })
  await wrapper.vm.$.setupState.act('refund')
  order.product = token
  await wrapper.vm.$.setupState.act('refund')
  await flushPromises()
  expect(adminCommerceApi.transitionManual).not.toHaveBeenCalled()
  expect(adminCommerceApi.manualOrder).toHaveBeenCalledTimes(1)
  expect(buttons()).toEqual([])
})

it('关闭请求冲突后回读到已履约额度单，只提示对账，不再发送变更', async () => {
  const order = await open('awaiting_payment', { source: 'manual', product: token })
  adminCommerceApi.transitionManual.mockRejectedValueOnce({ status: 409, message: '已履约' })
  adminCommerceApi.manualOrder.mockResolvedValueOnce({ ...order, status: 'fulfilled' })
  await wrapper.get('.detail .actions .ghost').trigger('click')
  await flushPromises()
  expect(adminCommerceApi.transitionManual).toHaveBeenCalledExactlyOnceWith('TEST', 'close', '')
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
