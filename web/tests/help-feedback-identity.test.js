// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import HelpCenter from '../src/views/HelpCenterView.vue'
const { vote, toast } = vi.hoisted(() => ({ vote: vi.fn(), toast: vi.fn() }))
vi.mock('../src/api', () => ({
  helpApi: {
    articles: async () => ['甲', '乙'].map((title, id) => ({ id, title, slug: title })),
    categories: async () => [],
    article: async (slug) => ({
      slug,
      title: slug,
      category: { name: '例题' },
      content: '合成正文',
    }),
    feedback: vote,
  },
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
it.each([true, false])('甲的延迟回执不会改变乙的反馈或提示（成功=%s）', async (ok) => {
  vote.mockReset()
  toast.mockClear()
  let finish
  vote.mockImplementationOnce(
    () =>
      new Promise((res, rej) => {
        finish = () => (ok ? res({}) : rej(new Error('合成失败')))
      }),
  )
  const w = mount(HelpCenter)
  await flushPromises()
  await w.findAll('.row')[0].trigger('click')
  await flushPromises()
  const submit = w.get('.feedback button')
  await submit.trigger('click')
  await submit.trigger('click')
  expect(vote).toHaveBeenCalledTimes(1)
  expect(vote).toHaveBeenCalledWith('甲', { helpful: true, comment: '' })
  await w.get('.article .link').trigger('click')
  await w.findAll('.row')[1].trigger('click')
  await flushPromises()
  finish()
  await flushPromises()
  expect(w.get('.article h2').text()).toBe('乙')
  expect(w.get('.feedback').text()).toContain('这篇内容对你有帮助吗')
  expect(toast).not.toHaveBeenCalled()
  await w.get('.feedback button').trigger('click')
  await flushPromises()
  expect(vote).toHaveBeenCalledTimes(2)
  expect(vote).toHaveBeenLastCalledWith('乙', { helpful: true, comment: '' })
  expect(w.get('.feedback').text()).toContain('你的反馈已记录')
  w.unmount()
})
