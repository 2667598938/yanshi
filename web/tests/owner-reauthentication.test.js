// @vitest-environment happy-dom
vi.mock('../src/components/OwnerAnnouncements.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/components/OwnerReauthentication.vue'
import Parent from '../src/views/auth/OwnerSecurityView.vue'
import { ownerRequest, ownerOperations } from '../src/api/owner'
vi.mock('../src/components/OwnerEmailQueue.vue', () => ({ default: { props: ['token'], template: '<div />' } }))
vi.mock('../src/components/OwnerInspirationQueue.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/components/OwnerMembers.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/api/owner', () => ({ ownerRequest: vi.fn(), ownerOperations: vi.fn() }))
let wrapper
beforeEach(() => { vi.clearAllMocks(); ownerRequest.mockResolvedValue({ receipt_id: 'reauth-receipt' }) })
afterEach(() => wrapper?.unmount())
async function show() { wrapper = mount(View, { props: { token: 'owner-private' } }); await wrapper.get('button').trigger('click') }
async function submit() {
  await wrapper.get('#owner-reauth-password').setValue('SyntheticOwner2028')
  await wrapper.get('#owner-reauth-code').setValue('123456')
  await wrapper.get('.owner-reauthentication form').trigger('submit'); await flushPromises()
}
it('验证成功显示回执，不请求登录或重新签发会话', async () => {
  await show(); await submit()
  expect(ownerRequest).toHaveBeenCalledTimes(1)
  expect(ownerRequest.mock.calls[0][0]).toBe('/reauthenticate')
  expect(ownerRequest.mock.calls[0][1].token).toBe('owner-private')
  expect(wrapper.text()).toContain('处理说明已保留，请核对后再次提交')
  expect(wrapper.text()).toContain('reauth-receipt'); expect(wrapper.find('form').exists()).toBe(false)
  expect(wrapper.html()).not.toContain('owner-private'); expect(wrapper.html()).not.toContain('SyntheticOwner2028')
})
it('普通验证失败不退出有效会话，密码与验证码清空后可以重试', async () => {
  ownerRequest.mockRejectedValueOnce(Object.assign(new Error('验证未通过'), { status: 403 }))
  await show(); await submit()
  expect(wrapper.get('[role=alert]').text()).toBe('验证未通过')
  expect(wrapper.get('#owner-reauth-password').element.value).toBe('')
  expect(wrapper.get('#owner-reauth-code').element.value).toBe('')
  expect(wrapper.emitted('session-invalid')).toBeUndefined()
  await submit(); expect(wrapper.text()).toContain('reauth-receipt')
})
it('真正失效的会话通知父页，不能用重新验证恢复已撤权 token', async () => {
  ownerRequest.mockRejectedValueOnce(Object.assign(new Error('会话已失效'), { status: 401 }))
  await show(); await submit(); expect(wrapper.emitted('session-invalid')).toHaveLength(1)
})
it('请求期间不能连点；输入不留在 DOM 中', async () => {
  let resolve
  ownerRequest.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await show(); await submit(); await wrapper.get('form').trigger('submit')
  expect(ownerRequest).toHaveBeenCalledTimes(1)
  expect(wrapper.get('#owner-reauth-password').element.value).toBe('')
  resolve({ receipt_id: 'r' }); await flushPromises()
})
it('离开页面取消请求并忽略迟到成功', async () => {
  let resolve
  ownerRequest.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  await show(); await submit(); const signal = ownerRequest.mock.calls[0][1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true); resolve({ receipt_id: 'r' }); await flushPromises()
  expect(wrapper.emitted('session-invalid')).toBeUndefined()
})
it('父页重新验证不卸载待办、不丢处理说明，也不自动重放失败审批', async () => {
  let attempts = 0, pending = true
  ownerRequest.mockImplementation(async path => {
    if (path === '/login') return { mfa_required: true }
    if (path === '/mfa') return { access_token: 'owner-private', principal: { id: 'o1', username: 'operator' }, receipt_id: 'login-r' }
    if (path.startsWith('/sessions')) return { page: 1, items: [] }
    if (path === '/reauthenticate') return { receipt_id: 'reauth-r' }
    throw new Error('Unexpected path')
  })
  ownerOperations.mockImplementation(async (path, options) => {
    if (path === '/work-queue') return { queues: [] }
    if (path === '/requests') return pending ? [{ id: 1, feature_label: '资料', user: { nickname: '测试账号' }, reason: '学习' }] : []
    if (path === '/resources' || path === '/receipts') return { items: [] }
    if (path === '/requests/1/review') {
      attempts += 1
      if (attempts === 1) throw Object.assign(new Error('需要近期二次验证'), { status: 403 })
      expect(options.body.note).toBe('保留这份审核说明'); pending = false; return { receipt_id: 'business-r' }
    }
    throw new Error('Unexpected operation')
  })
  wrapper = mount(Parent,{attachTo:document.body})
  await wrapper.get('#owner-username').setValue('operator'); await wrapper.get('#owner-password').setValue('SyntheticOwner2028')
  await wrapper.get('form').trigger('submit'); await flushPromises()
  await wrapper.get('#owner-code').setValue('123456'); await wrapper.get('form').trigger('submit'); await flushPromises()
  await wrapper.get('#request-note-1').setValue('保留这份审核说明')
  await wrapper.get('#owner-tab-members').trigger('click'); expect(wrapper.get('#owner-panel-work').isVisible()).toBe(false)
  await wrapper.get('#owner-tab-work').trigger('click'); expect(wrapper.get('#request-note-1').element.value).toBe('保留这份审核说明')
  await wrapper.get('.owner-work-queue form').trigger('submit'); await flushPromises(); expect(attempts).toBe(1)
  await wrapper.get('.owner-reauthentication button').trigger('click'); await submit()
  expect(wrapper.get('#request-note-1').element.value).toBe('保留这份审核说明'); expect(attempts).toBe(1)
  await wrapper.get('.owner-work-queue form').trigger('submit'); await flushPromises()
  expect(attempts).toBe(2); expect(wrapper.text()).toContain('business-r')
})
