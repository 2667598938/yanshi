// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminCommerce from '../src/views/AdminCommerceView.vue'
const { reviewRefund, syncRefund, refunds, toast } = vi.hoisted(() => ({
  reviewRefund: vi.fn(),
  syncRefund: vi.fn(),
  refunds: vi.fn(),
  toast: vi.fn(),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 17 } }) }))
vi.mock('../src/composables/useConfirm', () => ({
  confirmState: { visible: false, requestId: 1 },
  confirmCancel: vi.fn(),
  askInput: async (_, opts) => (opts.placeholder.includes('单号') ? 'TEST-A' : '合成复核'),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/api', () => ({
  adminCommerceApi: {
    config: async () => ({ payment_mode: 'manual' }),
    orders: async () => [],
    products: async () => [],
    finance: async () => null,
    refunds,
    reviewRefund,
    syncRefund,
  },
}))
for (const op of ['通过', '同步渠道结果']) {
  it.each([
    ['success', '系统已记录退款成功'],
    ['processing', '仍在处理中'],
    ['failed', '退款失败'],
    ['unexpected', '退款结果未确认'],
    ['HTTP', '退款结果未确认'],
    ['other_order', '退款结果未确认'],
  ])('%s：' + op + '只按本单回执说明状态', async (status, hint) => {
    vi.clearAllMocks()
    refunds.mockResolvedValue([
      {
        refund_no: 'TEST-A',
        order_no: 'ORDER-A',
        amount_cents: 100,
        status: op === '通过' ? 'requested' : 'processing',
      },
    ])
    const api = op === '通过' ? reviewRefund : syncRefund
    if (status === 'HTTP') api.mockRejectedValueOnce(new Error('模拟请求错误'))
    else
      api.mockResolvedValueOnce({
        refund_no: status === 'other_order' ? 'TEST-B' : 'TEST-A',
        status: status === 'other_order' ? 'success' : status,
      })
    const w = mount(AdminCommerce)
    await flushPromises()
    await w
      .findAll('button')
      .find((b) => b.text() === op)
      .trigger('click')
    await flushPromises()
    expect(api).toHaveBeenCalledTimes(1)
    expect(toast).toHaveBeenCalledWith(expect.stringContaining(hint))
    expect(toast.mock.calls.flat().join('')).not.toContain('已到账')
    w.unmount()
  })
}
