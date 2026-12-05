// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/components/OwnerEmailQueue.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner', () => ({ ownerOperations: vi.fn() }))
let wrapper, row
beforeEach(() => {
  vi.clearAllMocks(); row = { id: 9, user_id: 2, recipient_hint: '***@example.invalid', category: 'system', status: 'failed', attempts: 5, error: { message: '邮件服务认证失败' }, revision: 'a'.repeat(64), can_retry: true, content: 'private-body-must-not-display' }
  ownerOperations.mockImplementation(async (path, options) => {
    if (path.endsWith('/retry')) { row = { ...row, status: 'pending', can_retry: false }; return { result: { queued: true }, receipt_id: 'retry-r' } }
    const status = new URL('http://fixture'+path).searchParams.get('status')
    return { delivery_mode: 'local_test', items: status === 'all' || status === row.status ? [row] : [], next_before_id: null }
  })
})
afterEach(() => wrapper?.unmount())
async function show() { wrapper = mount(View, { props: { token: 'owner-private' } }); await flushPromises() }
async function choose() { await wrapper.findAll('button').find(b => b.text() === '处理任务 #9').trigger('click') }
it('只显示脱敏元数据，不把加载失败显示为没有异常', async () => {
  ownerOperations.mockRejectedValueOnce(new Error('连接失败')); await show()
  expect(wrapper.text()).toContain('邮件任务尚未读取成功'); expect(wrapper.text()).not.toContain('该状态暂无邮件任务')
  await wrapper.findAll('button').find(b => b.text() === '刷新邮件队列').trigger('click'); await flushPromises()
  expect(wrapper.text()).toContain('***@example.invalid'); expect(wrapper.text()).not.toContain('private-body-must-not-display')
  expect(wrapper.html()).not.toContain('owner-private')
})
it('需要明确确认并提交读取到的版本', async () => {
  await show(); await choose(); await wrapper.get('form').trigger('submit'); await flushPromises()
  expect(ownerOperations.mock.calls.filter(([path]) => path.endsWith('/retry'))).toHaveLength(0)
  await wrapper.get('input[type=checkbox]').setValue(true); await wrapper.get('form').trigger('submit'); await flushPromises()
  const call = ownerOperations.mock.calls.find(([path]) => path.endsWith('/retry'))
  expect(call[1].body).toEqual({ expected_revision: 'a'.repeat(64), confirm_send: true })
})
it('成功仅显示重新排队回执，刷新异常列表并通知概况更新', async () => {
  await show(); await choose(); await wrapper.get('input[type=checkbox]').setValue(true); await wrapper.get('form').trigger('submit'); await flushPromises()
  expect(wrapper.get('[role=status]').text()).toContain('已重新排队，尚不能确认收件人收到。回执：retry-r')
  expect(wrapper.text()).toContain('该状态暂无邮件任务'); expect(wrapper.emitted('queued')).toHaveLength(1)
})
it('任务版本变化时不冒充重试成功，刷新后重新确认', async () => {
  await show(); await choose()
  ownerOperations.mockRejectedValueOnce(Object.assign(new Error('邮件任务已变化'), { status: 409 }))
  await wrapper.get('input[type=checkbox]').setValue(true); await wrapper.get('form').trigger('submit'); await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toContain('邮件任务已变化'); expect(wrapper.emitted('queued')).toBeUndefined()
  await wrapper.findAll('button').find(b => b.text() === '刷新邮件队列').trigger('click'); await flushPromises()
  expect(wrapper.find('form').exists()).toBe(false)
})
it('切换状态取消旧确认，能按游标读取更多', async () => {
  await show(); await choose(); await wrapper.get('#owner-email-status').setValue('all'); await flushPromises()
  expect(wrapper.find('form').exists()).toBe(false)
  ownerOperations.mockResolvedValueOnce({ delivery_mode: 'local_test', items: [row], next_before_id: 9 })
  await wrapper.findAll('button').find(b => b.text() === '刷新邮件队列').trigger('click'); await flushPromises()
  ownerOperations.mockResolvedValueOnce({ delivery_mode: 'local_test', items: [{ ...row, id: 8 }], next_before_id: null })
  await wrapper.findAll('button').find(b => b.text() === '读取更多邮件任务').trigger('click'); await flushPromises()
  expect(ownerOperations.mock.calls.at(-1)[0]).toContain('before_id=9'); expect(wrapper.findAll('article')).toHaveLength(2)
})
it('失效会话通知父页清空私有状态', async () => {
  ownerOperations.mockRejectedValueOnce(Object.assign(new Error('会话已失效'), { status: 401 }))
  await show(); expect(wrapper.emitted('session-invalid')).toHaveLength(1)
})
it('离页取消请求并忽略迟到回执', async () => {
  await show(); await choose(); let resolve
  ownerOperations.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await wrapper.get('input[type=checkbox]').setValue(true); await wrapper.get('form').trigger('submit'); await flushPromises()
  const signal = ownerOperations.mock.calls.at(-1)[1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true); resolve({ receipt_id: 'r' }); await flushPromises()
  expect(wrapper.emitted('queued')).toBeUndefined()
})
