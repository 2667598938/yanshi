// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import HelpCenter from '../src/views/HelpCenterView.vue'
const { articles, push } = vi.hoisted(() => ({ articles: vi.fn(), push: vi.fn() }))
vi.mock('../src/api', () => ({ helpApi: { articles, categories: async () => [] } }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
it('输入关键词后仍可通过搜索框的说明读取完整示例', async () => {
  articles.mockResolvedValueOnce([])
  const w = mount(HelpCenter)
  await flushPromises()
  const input = w.get('input[aria-label="搜索帮助文章"]')
  const hintId = input.attributes('aria-describedby')
  expect(hintId).toBeTruthy()
  await input.setValue('会员')
  expect(w.get(`[id="${hintId}"]`).text()).toContain('人工订单、Token、退款')
  w.unmount()
})

it('失败不是空结果；原词重试成功为空时可前往已有工单页', async () => {
  articles
    .mockResolvedValueOnce([])
    .mockRejectedValueOnce(new Error('fixture'))
    .mockResolvedValueOnce([])
  const w = mount(HelpCenter)
  await flushPromises()
  await w.get('input').setValue('笔记')
  await w.get('input').trigger('keyup.enter')
  await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('暂时无法读取')
  expect(w.text()).not.toContain('没有找到相关文章')
  await w.get('[role=alert] button').trigger('click')
  await flushPromises()
  expect(articles).toHaveBeenLastCalledWith({ q: '笔记', category: '' })
  await w
    .findAll('button')
    .find((x) => x.text() === '前往客服工单')
    .trigger('click')
  expect(push).toHaveBeenCalledWith('/support')
  w.unmount()
})
