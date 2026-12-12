// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import ManualOrders from '../src/views/ManualOrdersView.vue'
const { list, push } = vi.hoisted(() => ({ list: vi.fn(), push: vi.fn() }))
vi.mock('../src/api', () => ({ commerceApi: { manualOrders: list } }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
it.each([
  { rows: [] },
  { rows: [{ order_no: 'A', status: 'awaiting_contact', product: { title: '合成商品' } }] },
])('故障不能说没有订单；同页重试后按真实结果显示', async ({ rows }) => {
  list.mockReset().mockRejectedValueOnce(new Error('503')).mockResolvedValueOnce(rows)
  const w = mount(ManualOrders)
  await flushPromises()
  expect(w.text()).not.toContain('还没有人工订单')
  await w.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(list).toHaveBeenCalledTimes(2)
  expect(push).not.toHaveBeenCalled()
  expect(w.text()).toContain(rows.length ? '待联系' : '还没有人工订单')
  w.unmount()
})
