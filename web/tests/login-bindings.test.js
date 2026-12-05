// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import LoginBindings from '../src/components/LoginBindings.vue'
import { authApi } from '../src/api'
const state = vi.hoisted(() => ({ auth: null, replace: vi.fn(), epoch: 0, query: {} }))
vi.mock('../src/api', () => ({ authApi: { bindings: vi.fn(), bindGitHub: vi.fn(), bindGoogle: vi.fn(), bindMicrosoft: vi.fn(), revokeBinding: vi.fn() } }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => state.auth }))
vi.mock('vue-router', () => ({ useRouter: () => ({ replace: state.replace }), useRoute: () => ({ query: state.query }) }))
vi.mock('../src/db', () => ({ localAccountScope: () => { const epoch = state.epoch; return { assertCurrent() { if (epoch !== state.epoch) throw new Error('账号已切换') } } } }))
const snapshot = (items = []) => ({ items, can_bind_github: true })
const github = { id: 4, provider: 'github', label: 'GitHub', nickname: 'my GitHub', available: true }
let wrapper
beforeEach(() => {
  vi.clearAllMocks(); state.epoch = 0; state.query = {}
  state.auth = reactive({ user: { id: 1 }, isAdmin: false, finishSessionRevocation: vi.fn(async () => { state.auth.user = null; state.epoch += 1; return true }) })
  authApi.bindings.mockResolvedValue(snapshot())
})
afterEach(() => wrapper?.unmount())
const click = async text => wrapper.findAll('button').find(b => b.text() === text).trigger('click')
async function show(items = []) {
  authApi.bindings.mockResolvedValue(snapshot(items)); wrapper = mount(LoginBindings); await flushPromises()
}
async function proof() { await wrapper.get('input[type=password]').setValue('Synthetic2028'); await wrapper.get('form').trigger('submit'); await flushPromises() }
it('失败不冒充未绑定，保留刷新入口和关闭渠道的历史绑定', async () => {
  authApi.bindings.mockRejectedValueOnce(new Error('连接失败')); wrapper = mount(LoginBindings); await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toBe('连接失败'); expect(wrapper.text()).not.toContain('尚未绑定')
  authApi.bindings.mockResolvedValue({ items: [{ ...github, available: false }], can_bind_github: false })
  await click('刷新登录方式'); await flushPromises()
  expect(wrapper.text()).toContain('渠道暂未开放，绑定仍保留'); expect(wrapper.find('[role=alert]').exists()).toBe(false)
  expect(wrapper.findAll('button').some(b => b.text() === '绑定 GitHub')).toBe(false)
})
it('密码失败清空输入并可重试，处理途中阻止重复提交', async () => {
  await show(); await click('绑定 GitHub'); let reject
  authApi.bindGitHub.mockImplementationOnce(() => new Promise((_, r) => { reject = r })); await proof()
  expect(wrapper.get('input').element.value).toBe(''); expect(wrapper.get('input').attributes('disabled')).toBeDefined()
  await wrapper.get('form').trigger('submit'); expect(authApi.bindGitHub).toHaveBeenCalledTimes(1)
  expect(authApi.bindGitHub).toHaveBeenCalledWith('Synthetic2028')
  reject(new Error('当前密码验证失败')); await flushPromises()
  expect(wrapper.get('[role=alert]').text()).toContain('当前密码验证失败')
  expect(wrapper.get('input').attributes('disabled')).toBeUndefined(); expect(wrapper.html()).not.toContain('Synthetic2028')
})
it('拒绝接口返回的非 GitHub 授权地址', async () => {
  await show(); await click('绑定 GitHub'); authApi.bindGitHub.mockResolvedValue({ url: 'https://evil.example.invalid/login/oauth/authorize' })
  await proof(); expect(wrapper.get('[role=alert]').text()).toContain('授权地址无效')
})
it('解绑提示全设备退出与数据保留，成功后重新登录', async () => {
  await show([github]); await click('解绑 GitHub')
  expect(wrapper.get('form').text()).toContain('全部登录设备'); expect(wrapper.get('form').text()).toContain('本机未同步数据会保留')
  authApi.revokeBinding.mockResolvedValue({ unbound: true, reauthenticate: true }); await proof()
  expect(authApi.revokeBinding).toHaveBeenCalledWith(4, 'Synthetic2028'); expect(state.auth.finishSessionRevocation).toHaveBeenCalledTimes(1)
  expect(state.replace).toHaveBeenCalledWith('/login')
})
it('解绑失败保留当前账号和绑定', async () => {
  await show([github]); await click('解绑 GitHub'); authApi.revokeBinding.mockRejectedValue(new Error('请保留其他可用登录方式')); await proof()
  expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled(); expect(wrapper.text()).toContain('my GitHub')
  expect(wrapper.get('[role=alert]').text()).toContain('其他可用登录方式')
})
it('A 换 B 再换 A，旧解绑响应不能退出新会话', async () => {
  await show([github]); await click('解绑 GitHub'); let resolve
  authApi.revokeBinding.mockImplementationOnce(() => new Promise(r => { resolve = r })); await proof()
  state.auth.user = { id: 2 }; state.epoch += 1; state.auth.user = { id: 1 }; state.epoch += 1; await flushPromises()
  resolve({ unbound: true, reauthenticate: true }); await flushPromises()
  expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled(); expect(state.replace).not.toHaveBeenCalled(); expect(wrapper.find('form').exists()).toBe(false)
})
it('旧账号迟到列表不覆盖新账号或泄露昵称', async () => {
  let resolve
  authApi.bindings.mockImplementationOnce(() => new Promise(r => { resolve = r })); wrapper = mount(LoginBindings)
  authApi.bindings.mockResolvedValue(snapshot()); state.auth.user = { id: 2 }; state.epoch += 1; await flushPromises()
  resolve(snapshot([github])); await flushPromises()
  expect(wrapper.text()).not.toContain('my GitHub'); expect(wrapper.text()).toContain('尚未绑定第三方')
})
it('离开页面后迟到解绑结果不能退出账号', async () => {
  await show([github]); await click('解绑 GitHub'); let resolve
  authApi.revokeBinding.mockImplementationOnce(() => new Promise(r => { resolve = r })); await proof(); wrapper.unmount()
  resolve({ unbound: true, reauthenticate: true }); await flushPromises(); expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled()
})
it('同账号本地库已更换时拒绝迟到响应，但解除忙碌状态供重新验证', async () => {
  await show([github]); await click('解绑 GitHub'); let resolve
  authApi.revokeBinding.mockImplementationOnce(() => new Promise(r => { resolve = r })); await proof()
  state.epoch += 1
  resolve({ unbound: true, reauthenticate: true }); await flushPromises()
  expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled()
  expect(wrapper.get('[role=alert]').text()).toContain('账号已切换')
  expect(wrapper.get('input').attributes('disabled')).toBeUndefined()
})

it.each(['cancelled', 'session_changed', 'conflict', 'unavailable', 'failed'])('回调 %s 只显示安全提示，并继续读取本人真实绑定列表', async (reason) => {
  state.query = { binding_error: reason, binding: 'github', code: 'do-not-display' }
  await show()
  expect(wrapper.get('[role=status]').text()).toMatch(/绑定|GitHub/)
  expect(wrapper.text()).toContain('尚未绑定第三方')
  expect(wrapper.text()).not.toContain('do-not-display')
  expect(wrapper.text()).not.toContain('绑定成功')
  expect(authApi.bindings).toHaveBeenCalledTimes(1)
})
it('未知回调提示不能将查询字符串注入页面', async () => {
  state.query = { binding_error: '<script>private-provider-detail</script>' }
  await show()
  expect(wrapper.text()).not.toContain('private-provider-detail')
  expect(wrapper.find('script').exists()).toBe(false)
})

it('Google 配置开放后显示真实绑定入口，重新验证密码并禁止混用 GitHub 授权地址', async () => {
  authApi.bindings.mockResolvedValue({ items: [], can_bind_github: false, can_bind_google: true })
  wrapper = mount(LoginBindings); await flushPromises(); await click('绑定 Google')
  expect(wrapper.get('form').text()).toContain('验证原账号并绑定 Google')
  authApi.bindGoogle.mockResolvedValue({ url: 'https://github.com/login/oauth/authorize' })
  await proof()
  expect(authApi.bindGoogle).toHaveBeenCalledWith('Synthetic2028')
  expect(authApi.bindGitHub).not.toHaveBeenCalled()
  expect(wrapper.get('[role=alert]').text()).toContain('授权地址无效')
})
it('未配置 Google 不显示可用入口，历史 Google 绑定仍可见并有解绑入口', async () => {
  authApi.bindings.mockResolvedValue({ items: [{ id: 8, provider: 'google', label: 'Google', available: false }], can_bind_github: false, can_bind_google: false })
  wrapper = mount(LoginBindings); await flushPromises()
  expect(wrapper.findAll('button').some(b => b.text() === '绑定 Google')).toBe(false)
  await click('解绑 Google')
  expect(wrapper.get('form').text()).toContain('确认解绑 Google')
  expect(wrapper.get('form').text()).toContain('本机未同步数据会保留')
})

it('Microsoft 绑定使用本人密码并拒绝非微软授权地址', async () => {
  authApi.bindings.mockResolvedValue({ items: [], can_bind_microsoft: true })
  wrapper = mount(LoginBindings); await flushPromises(); await click('绑定 Microsoft')
  expect(wrapper.get('form').text()).toContain('验证原账号并绑定 Microsoft')
  authApi.bindMicrosoft.mockResolvedValue({ url: 'https://untrusted.example.invalid/common/oauth2/v2.0/authorize' })
  await proof()
  expect(authApi.bindMicrosoft).toHaveBeenCalledWith('Synthetic2028')
  expect(wrapper.get('[role=alert]').text()).toContain('授权地址无效')
})
