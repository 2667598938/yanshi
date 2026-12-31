// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import AdminManualOrdersView from '../src/views/AdminManualOrdersView.vue'
import { adminCommerceApi as api } from '../src/api'
import { askConfirm } from '../src/composables/useConfirm'
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { orderNo: 'A' }, query: {} }),
  useRouter: () => ({}),
}))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn() }))
vi.mock('../src/api', () => ({
  adminApi: { members: async () => [] },
  adminCommerceApi: {
    manualOrders: async () => [],
    products: async () => [],
    manualOrder: vi.fn(),
    transitionManual: vi.fn(),
    cashReceipt: vi.fn(),
    reconcileReceipt: vi.fn(),
    recordRefund: vi.fn(),
  },
}))
const order = {
  order_no: 'A',
  source: 'manual',
  status: 'awaiting_review',
  amount_cents: 1234,
  currency: 'CNY',
  product: { title: '测试' },
}
const paid = { ...order, status: 'confirmed', confirmed_at: '2026-01-01T10:00:00Z' }
const receipt = {
  ...paid,
  payment_reference: 'payment-3',
  payment_channel: 'bank',
  confirmed_by: 1,
}
const missing = { status: 409, code: 40901, message: '人工收款凭证或权益状态异常，请人工核对' }
let w
beforeEach(() => {
  vi.resetAllMocks()
  api.cashReceipt.mockRejectedValue(missing)
})
afterEach(() => w?.unmount())
async function open(row = order) {
  api.manualOrder.mockResolvedValue(row)
  w = mount(AdminManualOrdersView)
  await flushPromises()
}
async function fill(refund = false) {
  await w.get('[name=amount]').setValue('1234')
  await w.get('[name=currency]').setValue('CNY')
  await w.get('[name=reference]').setValue('synthetic')
  if (refund) await w.get('[name=reason]').setValue('测试已退款')
  else await w.get('[name=channel]').setValue('bank')
  await w.get('.cash [type=checkbox]').setValue(true)
}
async function submit() {
  await w.get('.cash form').trigger('submit')
  await flushPromises()
}
it('无默认实收值，错金额、币种和未确认均拦截，仅一次发送独立凭证', async () => {
  await open()
  expect(w.get('[name=amount]').element.value).toBe('')
  expect(w.get('[name=currency]').element.value).toBe('')
  await fill()
  await w.get('[name=amount]').setValue('12.34')
  await submit()
  await w.get('[name=amount]').setValue('1234')
  await w.get('[name=currency]').setValue('USD')
  await submit()
  await w.get('[name=currency]').setValue('CNY')
  await w.get('.cash [type=checkbox]').setValue(false)
  await submit()
  expect(api.transitionManual).not.toHaveBeenCalled()
  await fill()
  api.transitionManual.mockResolvedValueOnce(paid)
  api.cashReceipt.mockResolvedValueOnce(receipt)
  await Promise.all([submit(), submit()])
  expect(api.transitionManual).toHaveBeenCalledExactlyOnceWith('A', 'confirm', '', {
    amount_cents: 1234,
    currency: 'CNY',
    channel: 'bank',
    reference: 'synthetic',
    received: true,
  })
  expect(w.get('.cash').text()).toContain('payment-3')
})
it.each([{ status: 404 }, { status: 403 }, { status: 409 }, new Error()])(
  '旧服务、权限或网络异常都不允许实收 %j',
  async (error) => {
    api.cashReceipt.mockRejectedValueOnce(error)
    await open()
    expect(w.find('.cash form').exists()).toBe(false)
    expect(w.get('.cash').text()).toContain('暂停操作')
    expect(api.transitionManual).not.toHaveBeenCalled()
  },
)
it('历史订单无匹配凭证禁止履约，补录只发独立核对请求', async () => {
  await open(paid)
  expect(w.get('.actions .primary').element.disabled).toBe(true)
  await fill()
  api.cashReceipt.mockResolvedValueOnce(receipt)
  await submit()
  expect(api.reconcileReceipt).toHaveBeenCalledTimes(1)
  expect(api.transitionManual).not.toHaveBeenCalled()
  expect(w.get('.actions .primary').element.disabled).toBe(false)
})
it('登记线下退款期间冻结履约，二次确认后只登记实际退款流水', async () => {
  api.cashReceipt.mockResolvedValue(receipt)
  await open(paid)
  await w.get('.cash button').trigger('click')
  await flushPromises()
  expect(w.get('.actions .primary').element.disabled).toBe(true)
  await fill(true)
  askConfirm.mockResolvedValueOnce(false).mockResolvedValueOnce(true)
  await submit()
  expect(api.recordRefund).not.toHaveBeenCalled()
  await submit()
  expect(api.recordRefund).toHaveBeenCalledExactlyOnceWith('A', {
    amount_cents: 1234,
    currency: 'CNY',
    refund_completed: true,
    refund_reference: 'synthetic',
    note: '测试已退款',
  })
  expect(api.transitionManual).not.toHaveBeenCalled()
})
it('实收提交失联后只重读原订单和回执', async () => {
  await open()
  await fill()
  api.transitionManual.mockRejectedValueOnce(new Error('断线'))
  api.manualOrder.mockResolvedValue(paid)
  api.cashReceipt.mockResolvedValueOnce(receipt)
  await submit()
  expect(api.transitionManual).toHaveBeenCalledTimes(1)
  expect(w.get('.cash').text()).toContain('payment-3')
})
