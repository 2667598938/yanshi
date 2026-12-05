// @vitest-environment happy-dom
vi.mock('../src/components/OwnerAnnouncements.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/components/OwnerCredentials.vue'
import Parent from '../src/views/auth/OwnerSecurityView.vue'
import { ownerRequest, ownerOperations } from '../src/api/owner'
vi.mock('../src/components/OwnerEmailQueue.vue', () => ({ default: { props: ['token'], template: '<div />' } }))
vi.mock('../src/components/OwnerInspirationQueue.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/components/OwnerMembers.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/api/owner', () => ({ ownerRequest: vi.fn(), ownerOperations: vi.fn() }))
let wrapper
beforeEach(() => { vi.clearAllMocks(); ownerRequest.mockResolvedValue({ receipt_id: 'security-r', revoked_sessions: 2, reauthentication_required: true }) })
afterEach(() => wrapper?.unmount())
async function click(text) { await wrapper.findAll('button').find(b => b.text() === text).trigger('click'); await flushPromises() }
async function show(action = '修改 Owner 密码') { wrapper = mount(View, { props: { token: 'owner-private' } }); await click(action) }
async function password(newValue = 'NewIndependentOwner2029', confirmation = newValue) {
  await wrapper.get('#owner-security-password').setValue('IndependentOwner2028')
  await wrapper.get('#owner-security-new').setValue(newValue)
  await wrapper.get('#owner-security-confirm').setValue(confirmation)
  await wrapper.get('.owner-credentials form').trigger('submit'); await flushPromises()
}
it('修改密码需要两次一致输入，成功发出退出事件且不自动登录', async () => {
  await show(); await password('NewIndependentOwner2029', 'Different2029')
  expect(ownerRequest).not.toHaveBeenCalled(); expect(wrapper.get('[role=alert]').text()).toContain('两次新密码不一致')
  await password(); expect(ownerRequest.mock.calls[0][0]).toBe('/password')
  expect(wrapper.emitted('sessions-ended')).toHaveLength(1)
  expect(wrapper.html()).not.toContain('NewIndependentOwner2029'); expect(wrapper.html()).not.toContain('owner-private')
})
it('全会话退出必须显式确认，包含当前会话', async () => {
  await show('退出全部 Owner 会话'); await wrapper.get('#owner-security-password').setValue('IndependentOwner2028')
  await wrapper.get('form').trigger('submit'); await flushPromises(); expect(ownerRequest).not.toHaveBeenCalled()
  await wrapper.get('input[type=checkbox]').setValue(true); await wrapper.get('form').trigger('submit'); await flushPromises()
  expect(ownerRequest.mock.calls[0][0]).toBe('/sessions/revoke-all')
  expect(ownerRequest.mock.calls[0][1].body.confirm_all).toBe(true)
})
it('证明失败保持登录，输入清空，可原地重新验证后重试', async () => {
  ownerRequest.mockRejectedValueOnce(Object.assign(new Error('请先重新验证'), { status: 403 }))
  await show(); await password()
  expect(wrapper.get('[role=alert]').text()).toContain('请先重新验证')
  expect(wrapper.get('#owner-security-password').element.value).toBe('')
  expect(wrapper.get('#owner-security-new').element.value).toBe('')
  expect(wrapper.emitted('session-invalid')).toBeUndefined(); expect(wrapper.emitted('sessions-ended')).toBeUndefined()
})
it('会话失效通知父页，不保留私有面板', async () => {
  ownerRequest.mockRejectedValueOnce(Object.assign(new Error('已失效'), { status: 401 }))
  await show(); await password(); expect(wrapper.emitted('session-invalid')).toHaveLength(1)
})
it('在途不能重复提交，离页取消并忽略迟到结果', async () => {
  let resolve
  ownerRequest.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await show(); await password(); await wrapper.get('form').trigger('submit')
  expect(ownerRequest).toHaveBeenCalledTimes(1)
  const signal = ownerRequest.mock.calls[0][1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true); resolve({ receipt_id: 'r' }); await flushPromises()
  expect(wrapper.emitted('sessions-ended')).toBeUndefined()
})

async function login(id, username = 'operator') {
  ownerRequest.mockImplementation(async path => {
    if (path === '/login') return { mfa_required: true }
    if (path === '/mfa') return { access_token: 'private-'+id, principal: { id, username }, receipt_id: 'login-r' }
    if (path.startsWith('/sessions')) return { page: 1, items: [] }
    if (path === '/password') return { receipt_id: 'changed-r', reauthentication_required: true }
    throw new Error('Unexpected path '+path)
  })
  await wrapper.get('#owner-username').setValue(username); await wrapper.get('#owner-password').setValue('NewIndependentOwner2029')
  await wrapper.get('form').trigger('submit'); await flushPromises()
  await wrapper.get('#owner-code').setValue('123456'); await wrapper.get('form').trigger('submit'); await flushPromises()
}
async function parentWithDraft() {
  ownerOperations.mockImplementation(async path => {
    if (path === '/work-queue') return { queues: [] }
    if (path === '/requests') return [{ id: 1, feature_label: '资料', user: { nickname: '测试' }, reason: '学习' }]
    if (path === '/resources' || path === '/receipts') return { items: [] }
    throw new Error('Unexpected operation')
  })
  wrapper = mount(Parent); await login('owner-a')
  await wrapper.get('#request-note-1').setValue('仅此 Owner 可恢复的说明')
  await click('修改 Owner 密码'); await password()
  expect(wrapper.find('#request-note-1').exists()).toBe(false)
  expect(wrapper.get('#owner-password').element.value).toBe('')
}
it('改密退出后同一 Owner 在当前页重新登录恢复说明，不恢复密码或旧 token', async () => {
  await parentWithDraft(); await login('owner-a')
  expect(wrapper.get('#request-note-1').element.value).toBe('仅此 Owner 可恢复的说明')
  expect(ownerOperations.mock.calls.at(-1)[1].token).toBe('private-owner-a')
})
it('换 Owner 后不恢复前一身份的处理说明', async () => {
  await parentWithDraft(); await login('owner-b', 'other-operator')
  expect(wrapper.get('#request-note-1').element.value).toBe('')
  expect(wrapper.html()).not.toContain('仅此 Owner 可恢复的说明')
})
