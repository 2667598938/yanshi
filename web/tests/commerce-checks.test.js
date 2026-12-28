// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, vi, expect } from 'vitest'
import CommerceChecks from '../src/components/CommerceChecks.vue'
import { adminCommerceApi as api } from '../src/api'
vi.mock('../src/api', () => ({ adminCommerceApi: { checks: vi.fn(), reviewCheck: vi.fn() } }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
it('仅标记差异复核，切换日期不带入旧结果', async () => {
  api.checks.mockResolvedValue({
    counts: { mismatch: 1 },
    total: 1,
    enabled: false,
    items: [{ subject: 'refund-1', order_no: 'YS1', status: 'mismatch', local_cents: 1900 }],
  })
  const w = mount(CommerceChecks)
  await w.find('button').trigger('click')
  await flushPromises()
  expect(w.text()).toContain('渠道查询未启用')
  expect(w.text()).toContain('未知')
  expect(w.text()).not.toContain('核对下一批')
  const submit = w.find('article button')
  expect(submit.element.disabled).toBe(true)
  await w.find('article input').setValue(' 原单待核 ')
  await submit.trigger('click')
  await flushPromises()
  expect(api.reviewCheck).toHaveBeenCalledWith('refund-1', '原单待核')
  await w.find('input[type=date]').setValue('2026-01-01')
  expect(w.text()).not.toContain('YS1')
})

it('以独立批次核对商户文件，显示未知费用并隔离不同批次', async () => {
  const row = {
    id: 4,
    day: '2026-12-28',
    rows: 1,
    provider: 'wechat',
    fee_yuan: null,
    payment_cents: 1900,
    refund_cents: 0,
  }
  api.importBill = vi.fn().mockResolvedValue(row)
  api.bill = vi
    .fn()
    .mockResolvedValueOnce({
      counts: { remote_only: 1 },
      total: 1,
      items: [{ subject: 'bill-4-0', status: 'remote_only', order_no: 'YS1', remote_cents: 1900 }],
    })
    .mockResolvedValueOnce({
      counts: { matched: 1 },
      total: 1,
      items: [{ subject: 'bill-3-0', status: 'matched', order_no: 'YS2' }],
    })
  api.bills = vi.fn().mockResolvedValue([{ ...row, id: 3 }])
  const w = mount(CommerceChecks)
  const click = async (label) => {
    await w
      .findAll('button')
      .find((b) => b.text().includes(label))
      .trigger('click')
    await flushPromises()
  }
  await click('商户账单')
  await w.find('input[type=date]').setValue(row.day)
  const input = w.find('input[type=file]')
  const file = new File(['data'], 'bill.csv')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await click('导入核对')
  expect(api.importBill).toHaveBeenCalledWith('wechat', row.day, file)
  expect(w.text()).toContain('仅账单有记录')
  expect(w.text()).toContain('手续费 未知')
  expect(w.text()).not.toContain('渠道查询未启用')
  await click('查看当日批次')
  await click('#3')
  expect(w.text()).toContain('YS2')
  expect(w.text()).not.toContain('YS1')
  await click('返回渠道查单')
  expect(w.text()).not.toContain('YS2')
})

it('跨日核对异常到账，区分原交易、异常交易和关单时间，复核后刷新队列', async () => {
  api.pendingReceipts = vi
    .fn()
    .mockResolvedValueOnce({
      counts: { duplicate_paid: 1, paid_after_close: 1 },
      total: 2,
      items: [
        {
          subject: 'payment-2',
          status: 'duplicate_paid',
          order_no: 'YS1',
          original_provider: 'wechat',
          provider: 'wechat',
          trade_no: 'first',
          remote_trade: 'second',
          source: 'query',
          checked_at: '2026-12-20T01:02:03Z',
          event_id: 'ev1',
        },
        {
          subject: 'payment-3',
          status: 'paid_after_close',
          order_no: 'YS2',
          provider: 'alipay',
          remote_trade: 'late',
          source: 'webhook',
          event_id: 'ev2',
          checked_at: '2026-12-25T00:00:00Z',
          closed_at: '2026-12-24T00:00:00Z',
        },
      ],
    })
    .mockResolvedValue({ counts: {}, total: 0, items: [] })
  const w = mount(CommerceChecks)
  const click = async (label) => {
    await w
      .findAll('button')
      .find((b) => b.text() === label)
      .trigger('click')
    await flushPromises()
  }
  await w.find('input[type=date]').setValue('')
  await click('待复核到账')
  expect(api.pendingReceipts).toHaveBeenCalledWith(0)
  expect(w.text()).toContain('待复核 2 笔')
  expect(w.text()).not.toContain('下载')
  expect(w.text()).not.toContain('核对下一批')
  const [duplicate, late] = w.findAll('article')
  expect(duplicate.text()).toContain('重复到账')
  expect(duplicate.text()).toContain('原交易 · 微信 · first')
  expect(duplicate.text()).toContain('异常交易 · second')
  expect(duplicate.text()).toContain('主动查单 · ev1')
  expect(late.text()).toContain('关单后到账')
  expect(late.text()).toContain('关单时间 · 2026-12-24')
  expect(late.text()).toContain('渠道通知 · ev2')
  await late.find('input').setValue(' 已对照渠道账单 ')
  await late.find('button').trigger('click')
  await flushPromises()
  expect(api.reviewCheck).toHaveBeenCalledWith('payment-3', '已对照渠道账单')
  expect(w.text()).toContain('待复核 0 笔')
  await click('返回渠道查单')
  expect(w.find('input[type=date]').exists()).toBe(true)
  expect(w.text()).not.toContain('YS2')
})
