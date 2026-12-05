// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/components/OwnerWorkQueue.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner', () => ({ ownerOperations: vi.fn() }))
let wrapper
const feature = { id: 1, feature_label: '资料功能', user: { nickname: '合成用户' }, reason: '学习资料', status: 'pending' }
const resource = { id: 2, title: '资料标题', intro: '测试介绍', url: 'https://example.invalid', revision: 3 }
let pending, available
beforeEach(() => {
  pending = [feature]; available = [resource]; vi.clearAllMocks()
  ownerOperations.mockImplementation(async (path, options) => {
    if (path === '/work-queue') return { queues: [{ key: 'requests', label: '功能申请待审批', count: pending.length }] }
    if (path === '/requests') return pending
    if (path === '/resources') return { items: available, next: null }
    if (path === '/receipts') return { items: [] }
    if (path.includes('/review')) { if (path.startsWith('/requests')) pending = []; else available = []; return { receipt_id: 'actual-receipt' } }
    throw new Error('unexpected path')
  })
})
afterEach(() => wrapper?.unmount())
async function show() { wrapper = mount(View, { props: { token: 'owner-private' } }); await flushPromises() }
it('加载真实待办并把独立 Owner 令牌用于各请求', async () => {
  await show(); expect(wrapper.text()).toContain('功能申请待审批：1'); expect(wrapper.text()).toContain('资料标题')
  expect(ownerOperations.mock.calls.every(([, options]) => options.token === 'owner-private')).toBe(true)
  expect(wrapper.html()).not.toContain('owner-private')
})
it('失败不能冒充没有待办，其他成功面板仍可用', async () => {
  const original = ownerOperations.getMockImplementation()
  ownerOperations.mockImplementation((path, options) => path === '/requests' ? Promise.reject(new Error('连接失败')) : original(path, options))
  await show(); expect(wrapper.text()).toContain('功能申请尚未读取成功'); expect(wrapper.text()).not.toContain('暂无待审批功能申请')
  expect(wrapper.text()).toContain('资料标题'); expect(wrapper.get('[role=alert]').text()).toContain('功能申请：连接失败')
})
it('审批成功显示真实回执，刷新后从待办中移除', async () => {
  await show(); await wrapper.findAll('form')[0].trigger('submit'); await flushPromises()
  expect(wrapper.text()).toContain('功能审批已处理，回执：actual-receipt')
  expect(wrapper.text()).toContain('暂无待审批功能申请')
  expect(ownerOperations.mock.calls.some(([path, options]) => path === '/requests/1/review' && options.body.action === 'approve')).toBe(true)
})
it('失败保留处理说明，允许刷新和重试', async () => {
  await show(); await wrapper.get('#request-action-1').setValue('reject'); await wrapper.get('#request-note-1').setValue('请补充完整理由')
  const original = ownerOperations.getMockImplementation()
  ownerOperations.mockImplementation((path, options) => path.endsWith('/review') ? Promise.reject(new Error('近期二次验证已过期')) : original(path, options))
  await wrapper.findAll('form')[0].trigger('submit'); await flushPromises()
  expect(wrapper.get('#request-note-1').element.value).toBe('请补充完整理由')
  expect(wrapper.get('[role=alert]').text()).toContain('近期二次验证已过期')
})
it('资料审核提交读取到的 revision，不能用旧版覆盖新内容', async () => {
  await show(); await wrapper.findAll('form')[1].trigger('submit'); await flushPromises()
  expect(ownerOperations.mock.calls.some(([path, options]) => path === '/resources/2/review' && options.body.expected_revision === 3)).toBe(true)
  expect(wrapper.text()).toContain('资料审核已处理，回执：actual-receipt')
})
it('离开页面取消在途请求，迟到结果不能写入界面', async () => {
  let resolve
  ownerOperations.mockImplementation(() => new Promise(r => { resolve = r }))
  wrapper = mount(View, { props: { token: 'owner-private' } }); await flushPromises()
  const signal = ownerOperations.mock.calls[0][1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true); resolve({ items: [] }); await flushPromises()
})
