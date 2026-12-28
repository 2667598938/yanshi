// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { commerceApi } from '../src/api'
import ManualOrderDetailView from '../src/views/ManualOrderDetailView.vue'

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
