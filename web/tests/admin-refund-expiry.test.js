// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { adminCommerceApi } from '../src/api'
import AdminCommerceView from '../src/views/AdminCommerceView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminCommerceApi: {
    config: async () => ({ payment_mode: 'sandbox' }),
    finance: async () => null,
    products: async () => [],
    orders: async () => [],
    refunds: vi.fn(),
  },
}))
vi.mock('../src/components/CommerceChecks.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/ProductShelf.vue', () => ({ default: { template: '<div />' } }))

it('已过期且无冻结的退款转人工核对，保留查单、驳回和零点数申请的审核入口', async () => {
  const base = {
    amount_cents: 300,
    benefit_kind: 'token',
    benefit_units: 3000,
    order_no: 'YS1',
    status: 'requested',
    held_units: 0,
    credit: { expires_at: '2025-12-12T00:00:00Z', expired: true },
  }
  adminCommerceApi.refunds.mockResolvedValue([
    { ...base, refund_no: 'RF1' },
    { ...base, refund_no: 'RF2', status: 'failed' },
    { ...base, refund_no: 'RF3', status: 'processing', held_units: 3000 },
    { ...base, refund_no: 'RF4', benefit_units: 0 },
    { ...base, refund_no: 'RF5', credit: { expires_at: null, expired: false } },
  ])
  const w = mount(AdminCommerceView, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  await w
    .findAll('button')
    .find((b) => b.text().includes('订单与退款'))
    .trigger('click')
  const rows = w.findAll('.row').filter((r) => r.find('.refund-terms').exists())
  expect(rows).toHaveLength(5)
  const actions = rows.map((r) => r.findAll('button').map((b) => b.text()))
  expect(actions).toEqual([
    ['驳回'],
    ['查询退款结果'],
    ['查询退款结果'],
    ['通过', '驳回'],
    ['通过', '驳回'],
  ])
  expect(rows[0].text()).toContain('人工核对')
  expect(rows[2].text()).toContain('过期额度不会退回')
  expect(rows[3].text()).not.toContain('无法新冻结')
  expect(rows[4].text()).toContain('无固定到期日')
  w.unmount()
})

it('后台停留到截止时只读一次新状态，再据此撤下自动退款操作', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date('2026-12-15T14:59:59Z'))
  const rows = (expired) =>
    ['RF1', 'RF2'].map((refund_no) => ({
      refund_no,
      amount_cents: 300,
      benefit_kind: 'token',
      benefit_units: 3000,
      order_no: 'YS1',
      status: 'requested',
      held_units: 0,
      credit: { expires_at: '2026-12-15T15:00:00Z', expired },
    }))
  adminCommerceApi.refunds
    .mockReset()
    .mockResolvedValueOnce(rows(false))
    .mockResolvedValue(rows(true))
  const w = mount(AdminCommerceView, { global: { stubs: { RouterLink: true } } })
  try {
    await flushPromises()
    await w
      .findAll('button')
      .find((b) => b.text().includes('订单与退款'))
      .trigger('click')
    expect(w.text()).toContain('通过')
    await vi.advanceTimersByTimeAsync(1000)
    await flushPromises()
    expect(adminCommerceApi.refunds).toHaveBeenCalledTimes(2)
    expect(w.text()).not.toContain('通过')
    expect(w.text()).toContain('人工核对')
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})
