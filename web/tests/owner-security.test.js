// @vitest-environment happy-dom
vi.mock('../src/components/OwnerAnnouncements.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/views/auth/OwnerSecurityView.vue'
import { ownerRequest } from '../src/api/owner'
import { authorizeRoute } from '../src/router/access'
vi.mock('../src/components/OwnerCredentials.vue', () => ({ default: { props: ['token'], template: '<div />' } }))
vi.mock('../src/components/OwnerReauthentication.vue', () => ({ default: { props: ['token'], template: '<div />' } }))
vi.mock('../src/components/OwnerWorkQueue.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/components/OwnerEmailQueue.vue', () => ({ default: { props: ['token'], template: '<div />' } }))
vi.mock('../src/components/OwnerInspirationQueue.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/components/OwnerMembers.vue', () => ({ default: { props: ['token', 'drafts'], template: '<div />' } }))
vi.mock('../src/api/owner', () => ({ ownerRequest: vi.fn() }))
let wrapper
beforeEach(() => { vi.clearAllMocks(); localStorage.clear(); sessionStorage.clear() })
afterEach(() => { wrapper?.unmount(); vi.restoreAllMocks() })
const click = async text => { await wrapper.findAll('button').find(b => b.text() === text).trigger('click'); await flushPromises() }
async function password() {
  await wrapper.get('#owner-username').setValue('operator')
  await wrapper.get('#owner-password').setValue('SyntheticOwner2028')
  await wrapper.get('form').trigger('submit'); await flushPromises()
}
async function otp() {
  await wrapper.get('#owner-code').setValue('123456')
  await wrapper.get('form').trigger('submit'); await flushPromises()
}
const list = { page: 1, has_more: false, items: [{ id: 's1', current: true, device_label: 'Browser', expires_at: '2026-12-05T12:00:00Z' }] }
function loginMocks() {
  ownerRequest.mockResolvedValueOnce({ mfa_required: true })
    .mockResolvedValueOnce({ access_token: 'owner-access-private', principal: { id: 'o1', username: 'operator' }, receipt_id: 'login-receipt' })
    .mockResolvedValueOnce(list)
}
it('独立 Owner 页面允许进入，但不靠用户或旧管理员身份授予后台权限', () => {
  for (const auth of [{ isLoggedIn: false }, { isLoggedIn: true, isSuperAdmin: true }]) {
    expect(authorizeRoute({ path: '/owner/security', meta: {} }, auth)).toBe(true)
  }
})
it('先密码再 MFA；不持久化凭据或把普通用户 token 用于 Owner 请求', async () => {
  const localWrites = vi.spyOn(localStorage, 'setItem'), sessionWrites = vi.spyOn(sessionStorage, 'setItem')
  loginMocks(); wrapper = mount(View); await password()
  expect(ownerRequest.mock.calls[0][0]).toBe('/login')
  expect(ownerRequest.mock.calls[0][1].body.password).toBe('SyntheticOwner2028')
  expect(wrapper.find('#owner-password').exists()).toBe(false)
  await otp(); expect(wrapper.text()).toContain('operator 的登录会话')
  expect(ownerRequest.mock.calls[2][0]).toBe('/sessions?page=1')
  expect(ownerRequest.mock.calls[2][1].token).toBe('owner-access-private')
  expect(wrapper.html()).not.toContain('owner-access-private')
  expect(localWrites).not.toHaveBeenCalled(); expect(sessionWrites).not.toHaveBeenCalled()
})
it('MFA 失败后清空凭据并要求重新验证密码', async () => {
  ownerRequest.mockResolvedValueOnce({ mfa_required: true }).mockRejectedValueOnce(new Error('二次验证失败'))
  wrapper = mount(View); await password(); await otp()
  expect(wrapper.get('[role=alert]').text()).toContain('二次验证失败')
  expect(wrapper.get('#owner-password').element.value).toBe('')
  expect(wrapper.find('#owner-code').exists()).toBe(false)
})
it('列表网络失败保留身份并提供重试，不能显示为零会话', async () => {
  ownerRequest.mockResolvedValueOnce({ mfa_required: true }).mockResolvedValueOnce({ access_token: 'o', principal: { id: 'o1', username: 'operator' } }).mockRejectedValueOnce(new Error('网络失败'))
  wrapper = mount(View); await password(); await otp()
  expect(wrapper.text()).toContain('会话列表尚未读取成功')
  ownerRequest.mockResolvedValueOnce(list); await click('刷新会话')
  expect(wrapper.text()).toContain('当前会话'); expect(wrapper.find('[role=alert]').exists()).toBe(false)
})
it('退出当前 Owner 会话显示回执并丢弃内存令牌', async () => {
  loginMocks(); wrapper = mount(View); await password(); await otp()
  ownerRequest.mockResolvedValueOnce({ current: true, receipt_id: 'revoke-receipt' })
  await click('退出当前会话')
  expect(wrapper.text()).toContain('回执：revoke-receipt')
  expect(wrapper.find('#owner-password').exists()).toBe(true)
  expect(wrapper.text()).not.toContain('operator 的登录会话')
})
it('会话失效返回独立密码验证界面，不调用普通账号退出', async () => {
  loginMocks(); wrapper = mount(View); await password(); await otp()
  ownerRequest.mockRejectedValueOnce(Object.assign(new Error('请重新验证'), { status: 401 }))
  await click('刷新会话'); expect(wrapper.find('#owner-password').exists()).toBe(true)
  expect(ownerRequest.mock.calls.every(([path]) => path !== '/logout')).toBe(true)
})
it('分页读取失败保留原列表，可重试', async () => {
  loginMocks(); wrapper = mount(View); await password(); await otp()
  ownerRequest.mockResolvedValueOnce({ ...list, has_more: true }); await click('刷新会话')
  ownerRequest.mockRejectedValueOnce(new Error('连接中断')); await click('下一页')
  expect(wrapper.text()).toContain('当前会话'); expect(ownerRequest.mock.calls.at(-1)[0]).toBe('/sessions?page=2')
})
it('离开页面取消请求，迟到响应不能留住 Owner 登录态', async () => {
  let resolve
  ownerRequest.mockImplementationOnce(() => new Promise(r => { resolve = r }))
  wrapper = mount(View); await password()
  const signal = ownerRequest.mock.calls[0][1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true)
  resolve({ mfa_required: true }); await flushPromises()
  expect(ownerRequest).toHaveBeenCalledTimes(1)
})
it('分类只展示当前工作区，切换不卸载子组件，账号安全与退出入口始终可达',async()=>{
 loginMocks();wrapper=mount(View,{attachTo:document.body});await password();await otp()
 expect(wrapper.get('#owner-panel-work').isVisible()).toBe(true);expect(wrapper.get('#owner-panel-security').isVisible()).toBe(false)
 await wrapper.get('#owner-tab-announcements').trigger('click');expect(wrapper.get('#owner-panel-announcements').isVisible()).toBe(true);expect(wrapper.get('#owner-panel-work').isVisible()).toBe(false)
 await click('管理与退出会话');expect(wrapper.get('#owner-panel-security').isVisible()).toBe(true);expect(wrapper.get('button').exists()).toBe(true)
 expect(wrapper.findAll('[role=tab][aria-selected=true]')).toHaveLength(1);expect(wrapper.findAll('[role=tab][tabindex="0"]')).toHaveLength(1)
})
it('导航支持左右方向、Home与End键，401清理后回到默认工作区',async()=>{
 loginMocks();wrapper=mount(View,{attachTo:document.body});await password();await otp()
 await wrapper.get('#owner-tab-work').trigger('keydown',{key:'ArrowLeft'});expect(wrapper.get('#owner-tab-security').attributes('aria-selected')).toBe('true');expect(document.activeElement.id).toBe('owner-tab-security')
 await wrapper.get('#owner-tab-security').trigger('keydown',{key:'Home'});expect(wrapper.get('#owner-tab-work').attributes('aria-selected')).toBe('true')
 await wrapper.get('#owner-tab-work').trigger('keydown',{key:'End'});expect(wrapper.get('#owner-panel-security').isVisible()).toBe(true)
 ownerRequest.mockRejectedValueOnce(Object.assign(new Error('会话失效'),{status:401}));await click('刷新会话');expect(wrapper.find('[role=tablist]').exists()).toBe(false)
 loginMocks();await password();await otp();expect(wrapper.get('#owner-panel-work').isVisible()).toBe(true)
})
