// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import AdminWorkQueue from '../src/components/AdminWorkQueue.vue'
import AdminView from '../src/views/AdminView.vue'
import AdminOperationsView from '../src/views/AdminOperationsView.vue'
import EmailJobsView from '../src/views/EmailJobsView.vue'
import { adminApi } from '../src/api'

const state = vi.hoisted(() => ({ query: {}, push: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ currentRoute: { value: { query: state.query } }, push: state.push, replace: state.replace, back: vi.fn() }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isAdmin: true }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({ adminApi: { workQueue: vi.fn(), overview: vi.fn(), members: vi.fn(), invites: vi.fn(), announcements: vi.fn(), requests: vi.fn(), reviewRequest: vi.fn(), config: vi.fn(), diagnostics: vi.fn(), auditLogs: vi.fn(), emailJobs: vi.fn() }, inspirationApi: { adminList: vi.fn() } }))
const snapshot = (count = 1) => ({ observed_at: '2026-12-04T10:00:00Z', queues: [
  { key: 'requests', label: '功能申请待审批', count }, { key: 'inspirations', label: '励志投稿待审核', count },
  { key: 'resources', label: '资料待审核', count }, { key: 'failed_emails', label: '通知邮件发送失败', count },
], recent_actions: count ? [{ id: 42, label: '通知邮件重新入队', created_at: '2026-12-04T10:00:00Z' }] : [] })
let wrapper
beforeEach(() => { state.query = {}; adminApi.workQueue.mockResolvedValue(snapshot()) })
afterEach(() => { wrapper?.unmount(); wrapper = null })

it('加载未完成和读取失败时不显示假零，刷新成功才显示实际空队列', async () => {
  let reject
  adminApi.workQueue.mockImplementationOnce(() => new Promise((_, fail) => { reject = fail }))
  wrapper = mount(AdminWorkQueue)
  expect(wrapper.get('[role="status"]').text()).toContain('正在读取')
  expect(wrapper.find('.queue-summary').exists()).toBe(false)
  reject(new Error('网络不可用')); await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('数量未知')
  adminApi.workQueue.mockResolvedValueOnce(snapshot(0))
  await wrapper.findAll('button').find(b => b.text() === '刷新待办').trigger('click'); await flushPromises()
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  expect(wrapper.get('.queue-summary').text()).toContain('待处理 0 项')
  expect(wrapper.findAll('.queue-card button').every(b => b.attributes('disabled') !== undefined)).toBe(true)
})

it('每种真实待办进入对应工作区，处理记录可定位原始审计记录', async () => {
  wrapper = mount(AdminWorkQueue); await flushPromises()
  const click = async text => wrapper.findAll('button').find(b => b.text() === text).trigger('click')
  await click('处理功能申请'); await click('审核励志投稿')
  expect(wrapper.emitted('open')).toEqual([['requests'], ['inspirations']])
  await click('进入资料审核'); expect(state.push).toHaveBeenLastCalledWith('/admin/resources')
  await click('查看失败邮件'); expect(state.push).toHaveBeenLastCalledWith('/admin/email-jobs?status=failed')
  await click('查看处理记录 #42'); expect(state.push).toHaveBeenLastCalledWith('/admin/operations?audit_id=42')
})

it('处理入口清除旧搜索条件，审批成功后刷新待办和处理记录', async () => {
  const pending = { id: 9, user: { id: 2, nickname: '合成同学' }, feature_label: '资料', status: 'pending', reason: '需要资料功能' }
  adminApi.overview.mockResolvedValue({ member_count: 1 }); adminApi.members.mockResolvedValue([])
  adminApi.invites.mockResolvedValue([]); adminApi.announcements.mockResolvedValue([]); adminApi.requests.mockResolvedValue([pending])
  adminApi.reviewRequest.mockResolvedValue({ ...pending, status: 'approved' })
  adminApi.workQueue.mockResolvedValueOnce(snapshot()).mockResolvedValueOnce({ ...snapshot(0), recent_actions: [{ id: 43, label: '功能审批处理', created_at: '2026-12-04T10:00:00Z' }] })
  wrapper = mount(AdminView, { global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } } }); await flushPromises()
  await wrapper.get('input[type="search"]').setValue('不匹配的旧搜索')
  await wrapper.findAll('button').find(b => b.text() === '处理功能申请').trigger('click'); await flushPromises()
  expect(wrapper.get('input[type="search"]').element.value).toBe('')
  expect(adminApi.requests).toHaveBeenCalledWith('pending')
  await wrapper.findAll('.req-actions button').find(b => b.text().includes('通过')).trigger('click'); await flushPromises()
  expect(adminApi.workQueue).toHaveBeenCalledTimes(2)
  expect(wrapper.get('.queue-summary').text()).toContain('待处理 0 项')
  expect(wrapper.text()).toContain('查看处理记录 #43')
})

it('邮件失败入口使用失败筛选，处理记录入口精确读取指定记录', async () => {
  state.query = { status: 'failed' }; adminApi.emailJobs.mockResolvedValue([])
  wrapper = mount(EmailJobsView); await flushPromises()
  expect(adminApi.emailJobs).toHaveBeenCalledWith('failed'); wrapper.unmount()
  state.query = { audit_id: '42' }
  adminApi.config.mockResolvedValue({ values: {}, revision: 1 }); adminApi.diagnostics.mockResolvedValue({})
  adminApi.auditLogs.mockResolvedValue([{ id: 42, action: 'email.retry', created_at: '2026-12-04T10:00:00Z', actor_id: 1, detail: '9' }])
  wrapper = mount(AdminOperationsView); await flushPromises()
  expect(adminApi.auditLogs).toHaveBeenCalledWith(100, { audit_id: 42, action: '' })
  expect(wrapper.text()).toContain('正在查看处理记录 #42')
})

it('取消指定记录后，迟到的旧查询不会覆盖全部处理记录', async () => {
  state.query = { audit_id: '42' }
  adminApi.config.mockResolvedValue({ values: {}, revision: 1 }); adminApi.diagnostics.mockResolvedValue({})
  let resolve
  adminApi.auditLogs.mockImplementationOnce(() => new Promise(done => { resolve = done }))
    .mockResolvedValueOnce([{ id: 43, action: 'admin.resource_review' }, { id: 42, action: 'email.retry' }])
  wrapper = mount(AdminOperationsView); await flushPromises()
  await wrapper.findAll('button').find(b => b.text() === '查看全部记录').trigger('click'); await flushPromises()
  resolve([{ id: 42, action: 'email.retry' }]); await flushPromises()
  expect(wrapper.findAll('.log-row')).toHaveLength(2)
  expect(wrapper.text()).not.toContain('正在查看处理记录 #42')
})

it('站点配置读取失败时，处理记录仍独立显示', async () => {
  adminApi.config.mockRejectedValueOnce(new Error('合成配置故障')); adminApi.diagnostics.mockResolvedValue({})
  adminApi.auditLogs.mockResolvedValueOnce([{ id: 42, action: 'email.retry', detail: '9' }])
  wrapper = mount(AdminOperationsView); await flushPromises()
  expect(wrapper.findAll('.log-row')).toHaveLength(1)
  expect(wrapper.get('.log-row').text()).toContain('email.retry')
})
