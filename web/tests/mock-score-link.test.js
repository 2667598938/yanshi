// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PapersView from '../src/features/study/pages/PapersView.vue'
import { http } from '../src/platform/http/client'

vi.mock('vue-router', () => ({
  useRouter: () => ({
    currentRoute: { value: { query: {
      mode: 'mock', subjectId: 'math', paperYear: '2025', elapsed: '155', mockSessionId: 'test-session',
    } } },
  }),
}))
vi.mock('../src/features/study/stores/subjects', () => ({
  useSubjectsStore: () => ({ active: [{ id: 'math', name: '数学' }] }),
}))
vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))

it('明确关联本次模考，冲突后保留输入，保存后下一刷不沿用计时', async () => {
  http.get.mockResolvedValue([])
  http.post.mockRejectedValueOnce(new Error('请先同步')).mockImplementation(async (_, body) => ({
    ...body, id: 1, elapsed_min: 155,
  }))
  const view = mount(PapersView)
  await flushPromises()
  const save = () => view.findAll('button').find((b) => b.text() === '保存得分').trigger('click')
  const link = view.get('[aria-label="关联本次模考"]')
  expect(link.element.checked).toBe(false)
  await link.setValue(true)
  await view.get('[placeholder="例如：120"]').setValue(108)
  await save()
  await flushPromises()
  expect(view.text()).toContain('请先同步')
  expect(http.post.mock.calls[0][1]).toEqual({
    year: 2025, subject: '数学', score: 108, attempt: 1, mock_session_id: 'test-session',
  })
  await save()
  await flushPromises()
  expect(view.text()).toContain('录分时净用时')
  expect(view.find('[aria-label="关联本次模考"]').exists()).toBe(false)
  await view.get('[placeholder="例如：120"]').setValue(121)
  await save()
  expect(http.post.mock.calls[2][1]).not.toHaveProperty('mock_session_id')
  view.unmount()
})
