// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import RefundRequest from '../src/components/RefundRequest.vue'
import { commerceApi as api } from '../src/api'
vi.mock('../src/api', () => ({ commerceApi: { refundPreview: vi.fn(), refund: vi.fn() } }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
it('金额精确到分，修改收回权益后重新确认', async () => {
  api.refundPreview.mockResolvedValue({
    remaining_cents: 1900,
    kind: 'membership',
    remaining_units: 30,
  })
  api.refund.mockResolvedValue({ refund_no: 'RF1' })
  const w = mount(RefundRequest, { props: { orderNo: 'YS1' } })
  await w.find('button').trigger('click')
  await flushPromises()
  const amount = w.find('input')
  await w.find('textarea').setValue('申请退回')
  await amount.setValue('0.001')
  expect(w.find('button').element.disabled).toBe(true)
  await amount.setValue('5.01')
  const units = w.find('input[inputmode=numeric]')
  await units.setValue('7')
  await w.find('input[type=checkbox]').setValue(true)
  await units.setValue('6')
  expect(w.find('button').element.disabled).toBe(true)
  await w.find('input[type=checkbox]').setValue(true)
  await w.find('form').trigger('submit')
  await flushPromises()
  expect(api.refund).toHaveBeenCalledWith('YS1', '申请退回', 501, 6)
  expect(w.emitted('submitted')).toHaveLength(1)
})

it.each([
  [{ expires_at: null, expired: false }, '无固定到期日'],
  [{ expires_at: '2099-04-15T11:10:00Z', expired: false }, '有效至'],
  [{ expires_at: '2099-04-15T11:10:00Z', expired: true }, '已过期'],
  [null, '到期时间待核对'],
  [undefined, '到期时间待核对'],
])('申请退款时展示原购买包的期限与冻结规则 %o', async (credit, term) => {
  api.refundPreview.mockResolvedValue({
    remaining_cents: 1900,
    kind: 'token',
    remaining_units: 1000,
    available_units: credit?.expired ? 0 : 800,
    credit,
  })
  const w = mount(RefundRequest, { props: { orderNo: 'YS1' } })
  await w.find('button').trigger('click')
  await flushPromises()
  expect(w.text()).toContain(term)
  if (credit?.expires_at) expect(w.text()).toContain('本地时间')
  if (credit?.expired) {
    expect(w.text()).toContain('无法新冻结')
    expect(w.text()).toContain('人工核对')
  } else if (credit?.expires_at !== null) {
    expect(w.text()).toContain('过期额度不会退回')
  } else {
    expect(w.text()).not.toContain('过期额度')
  }
  w.unmount()
})

it('试算页面跨过截止时刻即撤下旧可用点数，保留人工核对入口', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date('2026-12-15T14:59:59.000Z'))
  api.refundPreview.mockResolvedValue({
    kind: 'token',
    remaining_units: 500,
    remaining_cents: 100,
    available_units: 450,
    credit: { expires_at: '2026-12-15T15:00:00Z', expired: false },
  })
  const w = mount(RefundRequest, { props: { orderNo: 'YS1' } })
  try {
    await w.get('button').trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(999)
    expect(w.text()).toContain('试算可用 450 点')
    await vi.advanceTimersByTimeAsync(1)
    expect(w.text()).toContain('已过期')
    expect(w.text()).toContain('试算可用 0 点')
    expect(w.text()).not.toContain('450 点')
    expect(w.text()).toContain('人工核对')
    expect(w.find('textarea').exists()).toBe(true)
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})
