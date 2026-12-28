// @vitest-environment happy-dom
import { useAuthStore } from '../src/features/account/stores/auth'
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { http } from '../src/platform/http/client'
import DueQueue from '../src/features/study/components/DueQueue.vue'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn() } }))
const current = vi.hoisted(() => ({ value: true }))
vi.mock('../src/platform/db', () => ({
  localAccountScope: () => ({
    isCurrent: () => current.value,
    db: { mistakes: { get: async () => ({ _rev: 3 }) } },
  }),
}))
vi.mock('../src/platform/sync/engine', () => ({
  waitForSync: async () => {},
  syncNow: async () => true,
}))
const first = { kind: 'cloze', id: 1, question: '甲___', version: 1, occurrence: 'a', due_at: 1000 }
const second = { kind: 'mistake', id: '1', question: '同号错题', revision: 2, due_at: 1200 }
it('合并队列逐页查阅，错题版本已变时不打开旧轮次', async () => {
  current.value = true
  http.get
    .mockResolvedValueOnce({ items: [first], next: 'cursor', total: 2 })
    .mockResolvedValueOnce({ items: [second], next: null, total: 2 })
  const view = mount(DueQueue)
  await view.get('button').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('甲___')
  await view
    .findAll('button')
    .find((b) => b.text() === '下一页')
    .trigger('click')
  await flushPromises()
  expect(http.get).toHaveBeenLastCalledWith('/v3/reviews/due', { query: { after: 'cursor' } })
  await view
    .findAll('button')
    .find((b) => b.text().includes('同号错题'))
    .trigger('click')
  await flushPromises()
  expect(view.text()).toContain('版本已变化')
  expect(view.emitted('open')).toBeUndefined()
  view.unmount()
})
it('请求在换号后到达时不得显示前一账号题目', async () => {
  current.value = true
  let resolve
  http.get.mockReturnValueOnce(
    new Promise((done) => {
      resolve = done
    }),
  )
  const view = mount(DueQueue)
  await view.get('button').trigger('click')
  current.value = false
  resolve({ items: [second], next: null, total: 1 })
  await flushPromises()
  expect(view.text()).not.toContain('同号错题')
  view.unmount()
})
it('已经显示的题目在换号时立即收起', async () => {
  current.value = true
  const auth = useAuthStore()
  auth.user = { id: 34 }
  http.get.mockResolvedValueOnce({ items: [first], total: 1 })
  const view = mount(DueQueue)
  await view.get('button').trigger('click')
  await flushPromises()
  expect(view.text()).toContain('甲___')
  auth.user = { id: 35 }
  await flushPromises()
  expect(view.text()).not.toContain('甲___')
  view.unmount()
})
