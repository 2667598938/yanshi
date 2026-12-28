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
