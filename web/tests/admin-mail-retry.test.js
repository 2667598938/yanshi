// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import EmailJobsView from '../src/admin/notifications/EmailJobsView.vue'
import { adminApi } from '../src/api'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/api', () => ({ adminApi: { emailJobs: vi.fn(), retryEmail: vi.fn() } }))

it('迟到的失败列表不覆盖已发送筛选，也不恢复重发按钮', async () => {
  let finish
  adminApi.emailJobs.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
  adminApi.emailJobs.mockResolvedValueOnce([{ id: 1, status: 'sent', subject: '合成通知' }])
  const wrapper = mount(EmailJobsView)
  await wrapper.findAll('button').find((b) => b.text() === '已发送').trigger('click')
  await flushPromises()
  finish([{ id: 1, status: 'failed', subject: '合成通知' }])
  await flushPromises()
  expect(wrapper.get('.email-row').text()).toContain('已发送')
  expect(wrapper.text()).not.toContain('重新发送')
  wrapper.unmount()
})
