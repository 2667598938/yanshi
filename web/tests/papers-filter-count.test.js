// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Papers from '../src/views/PapersView.vue'
const { get } = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('../src/api/http', () => ({ http: { get } }))
it('三次成绩不标三套，科目矩阵只显示筛选范围', async () => {
  get.mockResolvedValueOnce([
    { id: 1, year: 2024, subject: '数学', score: 80, attempt: 1 },
    { id: 2, year: 2024, subject: '数学', score: 90, attempt: 2 },
    { id: 3, year: 2023, subject: '英语', score: 75, attempt: 1 },
  ])
  const w = mount(Papers)
  await flushPromises()
  const count = () => w.get('.summary-item strong').text()
  expect(count()).toBe('3 次')
  const sel = w.get('[aria-label="按科目筛选"]')
  await sel.setValue('数学')
  expect(count()).toBe('2 次')
  expect(w.get('.matrix').text()).not.toContain('英语')
  expect(w.get('.matrix').text()).not.toContain('2023 年')
  expect(w.get('.matrix').text()).toContain('二刷 90')
  await sel.setValue('政治')
  expect(count()).toBe('0 次')
  expect(w.find('.matrix').exists()).toBe(false)
  await sel.setValue('')
  expect(count()).toBe('3 次')
  expect(w.get('.matrix').text()).toContain('英语')
  w.unmount()
})
