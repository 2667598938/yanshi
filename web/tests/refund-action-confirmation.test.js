// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi, beforeEach } from 'vitest'
import View from '../src/views/AdminCommerceView.vue'
import { confirmState, confirmOk, confirmCancel } from '../src/composables/useConfirm'
const m = vi.hoisted(() => ({
  reviewRefund: vi.fn(),
  syncRefund: vi.fn(),
  refunds: vi.fn(),
  toast: vi.fn(),
  user: { id: 17 },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => m }))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: m.toast }) }))
vi.mock('../src/api', () => ({
  adminCommerceApi: {
    ...m,
    config: async () => ({}),
    orders: async () => [],
    products: async () => [],
    finance: async () => null,
  },
}))
beforeEach(() => {
  vi.clearAllMocks()
  m.user.id = 17
})
async function setup(label) {
  const row = {
    refund_no: 'R-A',
    order_no: 'O-A',
    amount_cents: 1234,
    reason: '合成原因',
    status: label === '重试退款' ? 'failed' : label === '同步渠道结果' ? 'processing' : 'requested',
  }
  m.refunds.mockResolvedValue([row])
  const w = mount(View, { attachTo: document.body })
  await flushPromises()
  const btn = w.findAll('button').find((b) => b.text() === label)
  return { w, btn, row }
}
it.each(['通过', '驳回', '重试退款', '同步渠道结果'])(
  '%s: cancel zero, valid deliberate confirmation one',
  async (label) => {
    const { w, btn } = await setup(label)
    await btn.trigger('click')
    expect(confirmState.message).toContain('O-A')
    expect(confirmState.message).toContain('¥12.34')
    expect(confirmState.message).toContain('合成原因')
    confirmCancel()
    await flushPromises()
    expect(m.reviewRefund).not.toHaveBeenCalled()
    expect(m.syncRefund).not.toHaveBeenCalled()
    await btn.trigger('click')
    await btn.trigger('click')
    confirmOk()
    expect(confirmState.error).toBeTruthy()
    confirmState.inputValue = label === '同步渠道结果' ? 'R-A' : '合成复核'
    confirmOk()
    await flushPromises()
    if (label === '同步渠道结果') {
      expect(m.syncRefund.mock.calls).toEqual([['R-A']])
      expect(m.reviewRefund).not.toHaveBeenCalled()
    } else {
      expect(m.reviewRefund.mock.calls).toEqual([
        ['R-A', label === '驳回' ? 'reject' : 'approve', '合成复核'],
      ])
      expect(m.syncRefund).not.toHaveBeenCalled()
    }
    w.unmount()
  },
)
it.each(['changed actor', 'wrong id', 'changed amount', 'unmounted'])(
  'stale or unmatched confirmation sends nothing: %s',
  async (mode) => {
    const { w, btn, row } = await setup('同步渠道结果')
    await btn.trigger('click')
    if (mode === 'changed actor') m.user.id = 18
    if (mode === 'changed amount') row.amount_cents++
    if (mode === 'unmounted') w.unmount()
    confirmState.inputValue = mode === 'wrong id' ? 'DIFFERENT' : 'R-A'
    confirmOk()
    await flushPromises()
    expect(m.syncRefund).not.toHaveBeenCalled()
    expect(m.reviewRefund).not.toHaveBeenCalled()
    if (mode !== 'unmounted') w.unmount()
  },
)
it('unknown review result cannot be reissued blindly from the same active page', async () => {
  const { w, btn } = await setup('重试退款')
  m.reviewRefund.mockRejectedValueOnce(new Error('unknown'))
  await btn.trigger('click')
  confirmState.inputValue = '合成复核'
  confirmOk()
  await flushPromises()
  await btn.trigger('click')
  expect(confirmState.visible).toBe(false)
  expect(m.reviewRefund).toHaveBeenCalledTimes(1)
  expect(m.toast.mock.lastCall[0]).toContain('先核对')
  w.unmount()
})
