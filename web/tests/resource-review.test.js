// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, it, expect, vi } from 'vitest'
import ResourceReviewView from '../src/views/ResourceReviewView.vue'
import { adminApi } from '../src/api'
const toast = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminApi: { resourceQueue: vi.fn(), reviewResource: vi.fn() },
  resourceApi: {},
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
let wrapper
afterEach(() => wrapper?.unmount())
it('审核提交当前版本，驳回需要原因，成功后刷新队列', async () => {
  adminApi.resourceQueue.mockResolvedValue({
    items: [
      {
        id: 4,
        title: '待审资料',
        url: 'https://example.com/share',
        review_status: 'pending',
        revision: 2,
      },
    ],
    next: null,
  })
  adminApi.reviewResource.mockResolvedValue({})
  wrapper = mount(ResourceReviewView)
  await flushPromises()
  const reject = () => wrapper.findAll('button').find((b) => b.text() === '驳回')
  await reject().trigger('click')
  expect(adminApi.reviewResource).not.toHaveBeenCalled()
  await wrapper.get('textarea').setValue('链接需要核实')
  await reject().trigger('click')
  await flushPromises()
  expect(adminApi.reviewResource).toHaveBeenCalledWith(4, {
    action: 'reject',
    expected_revision: 2,
    note: '链接需要核实',
  })
  expect(adminApi.resourceQueue).toHaveBeenCalledTimes(2)
})
const button = (text) => wrapper.findAll('button').find((b) => b.text() === text)
it('读取失败不是空队列，可重试到真实空结果', async () => {
  adminApi.resourceQueue
    .mockRejectedValueOnce(new Error('503'))
    .mockResolvedValueOnce({ items: [], next: null })
  wrapper = mount(ResourceReviewView)
  await flushPromises()
  expect(wrapper.find('.empty').exists()).toBe(false)
  await button('重试').trigger('click')
  await flushPromises()
  expect(wrapper.find('.empty').exists()).toBe(true)
})
it('切换后立即移除旧操作，迟到响应不覆盖失败的当前队列', async () => {
  let resolve
  adminApi.resourceQueue
    .mockResolvedValueOnce({
      items: [{ id: 3, title: '合成待审', review_status: 'pending' }],
      next: null,
    })
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          resolve = r
        }),
    )
    .mockRejectedValueOnce(new Error('503'))
  wrapper = mount(ResourceReviewView)
  await flushPromises()
  await button('已通过').trigger('click')
  expect(button('通过并公开')).toBeUndefined()
  await button('已驳回').trigger('click')
  await flushPromises()
  resolve({ items: [{ id: 5, title: '过时结果' }], next: null })
  await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toContain('读取失败')
  expect(wrapper.text()).not.toContain('过时结果')
  expect(wrapper.find('.empty').exists()).toBe(false)
})
