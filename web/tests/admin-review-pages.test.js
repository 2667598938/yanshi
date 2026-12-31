// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { http } from '../src/api/http'
import Commerce from '../src/views/AdminCommerceView.vue'
import Marketing from '../src/views/AdminMarketingView.vue'

vi.mock('../src/api/http', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/composables/useConfirm', () => ({
  askConfirm: async () => true,
  askInput: vi.fn(),
}))
vi.mock('../src/components/CommerceChecks.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/ProductShelf.vue', () => ({ default: { template: '<div />' } }))

it.each([
  [Commerce, '/admin/commerce/refunds', 'requested', 'refund_no'],
  [Marketing, '/admin/marketing/claims', 'pending', 'claim_no'],
])('待审列表 使用服务端总数，翻页后按申请编号处理并重置游标', async (view, path, status, key) => {
  const item = (id) => ({
    [key]: id,
    status,
    user_id: 42,
    amount_cents: 100,
    reward_snapshot: { type: 'token_units', value: { units: 2 }, campaign_title: '合成活动' },
  })
  let reviewed = false
  http.post.mockImplementation(async () => {
    reviewed = true
  })
  http.get.mockImplementation(async (url, { query } = {}) => {
    if (url !== path) return []
    if (!query?.paged) return [{ ...item('HISTORY'), status: 'rejected' }]
    expect(query.status).toBe(status)
    if (reviewed) return { items: [item('OLD')], total: 1, through: 9, next_after: null }
    if (query.after === 5 && query.through === 9)
      return { items: [item('NEXT')], total: 2, next_after: null, through: 9 }
    return { items: [item('OLD')], total: 2, next_after: 5, through: 9 }
  })
  const w = mount(view, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  async function click(root, label) {
    await root
      .findAll('button')
      .find((b) => b.text().includes(label))
      .trigger('click')
    await flushPromises()
  }
  if (view === Commerce) await click(w, '订单与退款')
  expect(w.text()).toContain('待审 2')
  expect(w.text()).toContain('OLD')
  if (view === Commerce) expect(w.text()).toContain('HISTORY')
  await click(w, '加载更多待审')
  expect(w.text()).toContain('NEXT')
  expect(w.text()).not.toContain('加载更多待审')
  await click(
    w.findAll('.row').find((r) => r.text().includes('NEXT')),
    '驳回',
  )
  expect(http.post).toHaveBeenCalledWith(
    path + '/NEXT/review',
    expect.objectContaining({ decision: 'reject' }),
  )
  expect(w.text()).toContain('待审 1')
  expect(w.text()).not.toContain('NEXT')
  w.unmount()
})

it('过期翻页响应不会覆盖审核后的刷新，待审数变化重新读取首屏', async () => {
  const { useReviewQueue } = await import('../src/composables/useReviewQueue')
  let resolvePage
  const read = vi.fn()
  const first = { items: [{ id: 1 }], total: 3, through: 3, next_after: 1 }
  read
    .mockResolvedValueOnce(first)
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolvePage = resolve
        }),
    )
    .mockResolvedValueOnce({ ...first, items: [{ id: 2 }], next_after: 2, total: 2 })
    .mockResolvedValueOnce({ items: [{ id: 3 }], total: 1, next_after: null })
    .mockResolvedValueOnce({ items: [{ id: 3 }], total: 1, next_after: null })
  const queue = useReviewQueue({ read, status: 'pending', key: 'id', toast: vi.fn() })
  await queue.refresh()
  const late = queue.more()
  await queue.more()
  await queue.refresh()
  resolvePage({ items: [{ id: 1 }], total: 2, next_after: null })
  await late
  expect(queue.rows.value).toEqual([{ id: 2 }])
  await queue.more()
  expect(queue.rows.value).toEqual([{ id: 3 }])
  expect(read).toHaveBeenCalledTimes(5)
  expect(read).toHaveBeenLastCalledWith({ status: 'pending', paged: true })
})

it('翻页断线后保留已读条目，按原游标重试并去重', async () => {
  const { useReviewQueue } = await import('../src/composables/useReviewQueue')
  const toast = vi.fn()
  const read = vi
    .fn()
    .mockResolvedValueOnce({ items: [{ id: 1 }], total: 2, through: 9, next_after: 5 })
    .mockRejectedValueOnce(new Error('断线'))
    .mockResolvedValueOnce({
      items: [{ id: 1 }, { id: 2 }],
      total: 2,
      through: 9,
      next_after: null,
    })
  const queue = useReviewQueue({ read, status: 'pending', key: 'id', toast })
  await queue.refresh()
  await queue.more()
  expect(toast).toHaveBeenCalledWith('断线')
  expect(queue.rows.value).toEqual([{ id: 1 }])
  expect(queue.loadingMore.value).toBe(false)
  await queue.more()
  expect(read.mock.calls[2]).toEqual(read.mock.calls[1])
  expect(queue.rows.value).toEqual([{ id: 1 }, { id: 2 }])
  expect(queue.cursor.value).toBeNull()
})
