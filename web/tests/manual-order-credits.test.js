// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { commerceApi } from '../src/api'
import { fmtDateTime } from '../src/shared/utils/time'
import ManualOrderDetailView from '../src/features/commerce/pages/ManualOrderDetailView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { orderNo: 'M1' } }),
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('../src/api', () => ({
  attachmentApi: {},
  commerceApi: { manualOrder: vi.fn() },
}))

it.each([
  ['gift', 7, '后台赠送 · 500 点 AI 额度 · 有效期 7 天'],
  ['manual', 21, '500 点 AI 额度 · 有效期 21 天'],
  ['manual', null, '500 点 AI 额度 · 无固定到期日'],
])('人工单区分赠送与新旧购买期限 (%s, %s)', async (source, days, expected) => {
  commerceApi.manualOrder.mockResolvedValue({
    order_no: 'M1',
    status: 'fulfilled',
    source,
    product: { kind: 'token', title: '学习包', token_units: 500, token_valid_days: days },
  })
  const wrapper = mount(ManualOrderDetailView, { global: { stubs: { OperationContacts: true } } })
  await flushPromises()
  expect(wrapper.get('.order-card').text()).toContain(expected)
  wrapper.unmount()
})

it.each([
  ['2020-12-31T23:05:00Z', '已过期'],
  ['2099-12-31T23:05:00Z', '有效至'],
  [null, '到期时间待核对'],
])('后台赠额回读到账期限 %s', async (stamp, status) => {
  commerceApi.manualOrder.mockResolvedValue({
    order_no: 'M2',
    source: 'gift',
    status: 'fulfilled',
    token_expires_at: stamp,
    product: { kind: 'token', title: '学习包', token_units: 500, token_valid_days: 7 },
  })
  const w = mount(ManualOrderDetailView, { global: { stubs: { OperationContacts: true } } })
  await flushPromises()
  expect(w.get('.order-card').text()).toContain(status)
  if (stamp) expect(w.get('.order-card').text()).toContain(fmtDateTime(stamp))
  w.unmount()
})
