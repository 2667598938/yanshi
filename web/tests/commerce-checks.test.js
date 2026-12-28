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
