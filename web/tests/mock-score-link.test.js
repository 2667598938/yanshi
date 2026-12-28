// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PapersView from '../src/features/study/pages/PapersView.vue'
import { http } from '../src/platform/http/client'

vi.mock('vue-router', () => ({
  useRouter: () => ({
    currentRoute: {
      value: {
        query: {
          mode: 'mock',
          subjectId: 'math',
          paperYear: '2025',
          elapsed: '155',
          mockSessionId: 'test-session',
        },
      },
    },
  }),
}))
vi.mock('../src/features/study/stores/subjects', () => ({
  useSubjectsStore: () => ({ active: [{ id: 'math', name: '数学' }] }),
}))
vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))

it('明确关联本次模考，冲突后保留输入，保存后下一刷不沿用计时', async () => {
  http.get.mockResolvedValue([])
  http.post.mockRejectedValueOnce(new Error('请先同步')).mockImplementation(async (_, body) => ({
    ...body,
    id: 1,
    elapsed_min: 155,
  }))
  const view = mount(PapersView)
  await flushPromises()
  const save = () =>
    view
      .findAll('button')
      .find((b) => b.text() === '保存得分')
      .trigger('click')
  const link = view.get('[aria-label="关联本次模考"]')
  expect(link.element.checked).toBe(false)
  await link.setValue(true)
  await view.get('[placeholder="例如：120"]').setValue(108)
  await save()
  await flushPromises()
  expect(view.text()).toContain('请先同步')
  expect(http.post.mock.calls[0][1]).toEqual({
    year: 2025,
    subject: '数学',
    score: 108,
    attempt: 1,
    mock_session_id: 'test-session',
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

it('按章节核对错题与套卷，翻页时排序变化不混入另一章', async () => {
  const point = {
    chapter: '换元',
    subject: '数学',
    subject_id: 'math',
    action: '重做到期错题',
    open: 6,
    due: 1,
    forgotten: 2,
    paper_count: 1,
    evidence: {
      mistakes: [{ id: 'a', due: true, forgotten: false }],
      paper_ids: [7],
      mistakes_has_more: true,
      papers_has_more: false,
    },
  }
  http.get
    .mockReset()
    .mockResolvedValueOnce([{ id: 7, subject: '数学', year: 2025, score: 109, attempt: 1 }])
    .mockResolvedValueOnce({ weak_points_total: 2, weak_points: [point] })
    .mockResolvedValueOnce({ weak_points_total: 2, weak_points: [{ ...point, chapter: '数列' }] })
  const view = mount(PapersView)
  await flushPromises()
  await view.get('[aria-label="核对薄弱章节"]').trigger('click')
  await flushPromises()
  expect(view.get('.weak-review').text()).toContain('换元')
  expect(view.get('.weak-review').text()).toContain('109 分')
  await view.get('[aria-label="下一页依据"]').trigger('click')
  await flushPromises()
  expect(http.get).toHaveBeenLastCalledWith('/v3/study-analysis', {
    query: { offset: 0, limit: 1, evidence_offset: 5, evidence_limit: 5 },
  })
  expect(view.get('.weak-review').text()).toContain('章节顺序已变化')
  expect(view.get('.weak-review').text()).not.toContain('数列')
  view.unmount()
})
