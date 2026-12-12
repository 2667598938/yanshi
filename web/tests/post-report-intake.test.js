// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Action from '../src/components/PostReportAction.vue'
import Queue from '../src/components/PendingPostReports.vue'
import { postApi, adminCockpitApi } from '../src/api'
vi.mock('../src/api', () => ({
  postApi: { report: vi.fn() },
  adminCockpitApi: { reports: vi.fn() },
}))
it('本人看到已受理回执，读取待审时不派发新请求', async () => {
  const w = mount(Action, { props: { postId: 8, intake: { receipt: 5 } } })
  expect(w.get('[role=status]').text()).toContain('#5')
  expect(w.find('form').exists()).toBe(false)
  expect(postApi.report).not.toHaveBeenCalled()
})
it('网络失败不报告成功，重试仅提交选定类别', async () => {
  const w = mount(Action, { props: { postId: 8, intake: { receipt: null } } })
  await w.get('button').trigger('click')
  await w.get('select').setValue('other')
  postApi.report.mockRejectedValueOnce(new Error()).mockResolvedValueOnce({ receipt: 5 })
  await w.get('form').trigger('submit')
  await flushPromises()
  expect(w.text()).toContain('未能确认')
  await w.get('form').trigger('submit')
  await flushPromises()
  expect(postApi.report).toHaveBeenLastCalledWith(8, 'other')
  expect(w.text()).toContain('回执 #5')
})
it('只读管理员刷新看到新增回执，不提供处罚动作', async () => {
  adminCockpitApi.reports
    .mockResolvedValueOnce({ items: [], next: null })
    .mockResolvedValueOnce({ items: [{ receipt: 5, post_id: 8, reason: 'other' }], next: null })
  const w = mount(Queue)
  await flushPromises()
  expect(w.text()).toContain('暂无待审')
  await w.get('button').trigger('click')
  await flushPromises()
  expect(w.get('li').text()).toContain('回执 #5 · 动态 #8')
  expect(w.findAll('button')).toHaveLength(1)
})
