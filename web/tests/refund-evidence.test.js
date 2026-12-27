// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { expect, it, vi } from 'vitest'
import { adminCommerceApi } from '../src/api'
import AdminCommerceView from '../src/admin/commerce/AdminCommerceView.vue'

vi.mock('../src/api', () => ({
  adminCommerceApi: {
    config: async () => ({ payment_mode: 'manual' }),
    products: async () => [],
    orders: async () => [],
    refunds: vi.fn(),
    finance: async () => ({
      net_cents: 2900,
      unconfirmed_over_7_days: { count: 1, amount_cents: 1900 },
    }),
    reviewRefund: vi.fn(),
    syncRefund: vi.fn(),
  },
}))

it('未决金额与已退款净额分列，缺凭据时只查原渠道，不能重发', async () => {
  const router = createRouter({ history: createMemoryHistory(), routes: [] })
  const refund = {
    cursor: 3,
    status: 'processing',
    membership_evidence: 'missing',
    order_no: 'original',
    refund_no: 'waiting',
    amount_cents: 1900,
    reviewed_at: '2026-12-01T00:00:00',
  }
  adminCommerceApi.refunds.mockResolvedValue([refund])
  const view = mount(AdminCommerceView, {
    global: { plugins: [router], stubs: { RouterLink: true } },
  })
  try {
    await flushPromises()
    expect(view.text()).toContain('1 笔共 ¥19.00')
    expect(view.text()).toContain('未从净额扣除')
    expect(view.text()).toContain('¥29.00')
    await view
      .findAll('button')
      .find((b) => b.text().includes('满 7 天'))
      .trigger('click')
    await flushPromises()
    expect(adminCommerceApi.refunds).toHaveBeenLastCalledWith({ waiting_days: 7 })
    expect(view.get('.row').text()).toContain('缺少原订单会员期凭据')
    expect(view.get('.row').text()).toContain('2026-12-01')
    expect(
      view
        .get('.row')
        .findAll('button')
        .map((b) => b.text()),
    ).toEqual(['同步渠道结果'])
    expect(adminCommerceApi.reviewRefund).not.toHaveBeenCalled()
    expect(adminCommerceApi.syncRefund).not.toHaveBeenCalled()
  } finally {
    view.unmount()
  }
})

it('原单实收和权益不符时禁止通过或重发，仍允许查单', async () => {
  const router = createRouter({ history: createMemoryHistory(), routes: [] })
  adminCommerceApi.refunds.mockResolvedValue(
    ['requested', 'failed'].map((status) => ({
      status,
      refund_no: status,
      ledger_evidence: 'mismatch',
      amount_cents: 1900,
    })),
  )
  const view = mount(AdminCommerceView, {
    global: { plugins: [router], stubs: { RouterLink: true } },
  })
  try {
    await flushPromises()
    const [first, second] = view.findAll('.row')
    expect(first.text()).toContain('请人工对账')
    expect(first.get('button').element.disabled).toBe(true)
    expect(second.text()).toContain('同步渠道结果')
    expect(second.text()).not.toContain('重试退款')
  } finally {
    view.unmount()
  }
})
