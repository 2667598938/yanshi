// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import OrdersView from '../src/views/OrdersView.vue'
import { commerceApi } from '../src/api'
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: {} }),
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('../src/api', () => ({ commerceApi: { orders: vi.fn() } }))
it('distinguishes an unread list from a confirmed empty list and discloses the page boundary', async () => {
  commerceApi.orders
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(
      Array.from({ length: 50 }, (_, i) => ({
        order_no: 'example-' + i,
        product: { title: '练习商品' },
        status: 'closed',
      })),
    )
  const w = mount(OrdersView)
  await flushPromises()
  expect(w.get('[role=status]').text()).toContain('暂时无法确认记录')
  expect(w.text()).not.toContain('暂无非人工订单')
  await w.get('[role=status] button').trigger('click')
  await flushPromises()
  expect(w.findAll('.order-row')).toHaveLength(50)
  expect(w.text()).toContain('最多显示最近 50 笔非人工订单')
  expect(commerceApi.orders).toHaveBeenCalledTimes(2)
  w.unmount()
})
