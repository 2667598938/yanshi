// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import AuthView from '../src/views/auth/AuthView.vue'
import { authApi, publicApi } from '../src/api'
const state = vi.hoisted(() => ({
  route: { query: {} },
  replace: vi.fn(),
  push: vi.fn(),
  auth: {
    login: vi.fn(),
    emailLogin: vi.fn(),
    confirmEmailRegistration: vi.fn(),
    register: vi.fn(),
    phoneLogin: vi.fn(),
    exchangeOAuth: vi.fn(),
  },
}))
vi.mock('vue-router', () => ({
  useRoute: () => state.route,
  useRouter: () => ({ replace: state.replace, push: state.push }),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => state.auth }))
vi.mock('../src/sync/engine', () => ({ initSyncForUser: vi.fn() }))
vi.mock('../src/api', () => ({
  authApi: {
    sendCode: vi.fn(),
    cancelEmailRegistration: vi.fn(),
    resetPassword: vi.fn(),
    phoneSendCode: vi.fn(),
    oauthAuthorize: vi.fn(),
  },
  publicApi: { config: vi.fn(), legal: vi.fn() },
}))
let wrapper
beforeEach(() => {
  vi.resetAllMocks()
  state.route.query = { redirect: '/rooms/1' }
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    email_code_available: true,
    enabled_auth_channels: ['email'],
    registration_open: false,
  })
  publicApi.legal.mockResolvedValue({
    document_set_id: 'a'.repeat(64),
    version: '2026-10-29',
    terms: '用户协议内容',
    privacy: '隐私政策内容',
    disclaimer: '免责声明内容',
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})
async function render() {
  wrapper = mount(AuthView, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
}
async function click(text) {
  await wrapper
    .findAll('button')
    .find((button) => button.text() === text)
    .trigger('click')
  await flushPromises()
}
async function submit() {
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

it('Unbound 品牌场景不依赖远程插画，仍能正常输入并登录', async () => {
  await render()
  expect(wrapper.find('.auth-intro .login-scene svg').exists()).toBe(true)
  expect(wrapper.find('.mobile-brand .scene-compact svg').exists()).toBe(true)
  expect(wrapper.find('.pixel-scene img').exists()).toBe(false)
  await click('账号密码')
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-password').setValue('Password2026')
  await submit()
  expect(state.auth.login).toHaveBeenCalledExactlyOnceWith('user@example.com', 'Password2026', true)
})

it('内测只显示密码登录，忽略注册入口、第三方渠道和OAuth票据', async () => {
  state.route.query = { redirect: '/ai', mode: 'register', oauth_ticket: 'old-ticket' }
  publicApi.config.mockResolvedValue({
    auth_password_only: true,
    registration_open: true,
    enabled_auth_channels: ['email', 'phone', 'qq'],
  })
  await render()
  expect(wrapper.find('.mode-switch').exists()).toBe(false)
  expect(wrapper.find('.tabs').exists()).toBe(false)
  expect(wrapper.findAll('.tp-btn')).toHaveLength(0)
  expect(wrapper.find('#auth-email-code').exists()).toBe(false)
  expect(state.auth.exchangeOAuth).not.toHaveBeenCalled()
  await wrapper.get('#auth-email').setValue('admin@example.com')
  await wrapper.get('#auth-password').setValue('Password2026')
  await submit()
  expect(state.auth.login).toHaveBeenCalledExactlyOnceWith(
    'admin@example.com',
    'Password2026',
    true,
  )
  expect(state.replace).toHaveBeenCalledWith('/ai')
})

it('配置读取失败仍可密码登录，加载提示结束且能找回密码', async () => {
  publicApi.config.mockRejectedValueOnce(new Error('offline'))
  await render()
  expect(wrapper.text()).not.toContain('正在确认登录方式')
  expect(wrapper.find('.mode-switch').exists()).toBe(false)
  expect(wrapper.find('#auth-password').exists()).toBe(true)
  await wrapper.get('.forgot-btn').trigger('click')
  await flushPromises()
  expect(wrapper.find('#auth-email-code').exists()).toBe(true)
  await click('返回邮箱登录')
  expect(wrapper.find('#auth-password').exists()).toBe(true)
  expect(wrapper.find('#auth-email-code').exists()).toBe(false)
})

it('未开放的第三方渠道不显示占位按钮，关闭注册时不承诺自动创建账号', async () => {
  await render()
  expect(wrapper.findAll('.tp-btn')).toHaveLength(0)
  expect(wrapper.get('.methods-dialog').attributes('open')).toBeUndefined()
  expect(wrapper.get('.admission-note').text()).toContain('注册暂未开放')
  expect(wrapper.find('.tabs').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('先看看今日')
  expect(wrapper.find('.browse-link').exists()).toBe(false)
  expect(wrapper.get('button[type="submit"]').text()).toBe('验证并登录')
})
it('按实际配置登记全部 13 项方式，只为已有能力展示登录按钮', async () => {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    email_code_available: false,
    enabled_auth_channels: ['email', 'phone', 'google', 'passkey'],
  })
  await render()
  const methods = wrapper.findAll('.channel-tile')
  await wrapper.get('.more-login-trigger').trigger('click')
  expect(wrapper.get('.methods-dialog').element.open).toBe(true)
  expect(methods).toHaveLength(13)
  expect(
    methods
      .filter((item) => item.element.tagName === 'BUTTON')
      .map((item) => item.get('span:nth-child(2)').text()),
  ).toEqual(['邮箱密码', '手机号验证码'])
  expect(wrapper.findAll('.tp-btn').map((button) => button.text())).toEqual(['手机号'])
  expect(wrapper.find('#auth-password').exists()).toBe(true)
  await methods.find((item) => item.text().includes('手机号验证码')).trigger('click')
  expect(wrapper.get('#auth-phone').exists()).toBe(true)
})
it('登录方式读取失败时区分未知与内测，确认后更新状态', async () => {
  publicApi.config.mockRejectedValueOnce(new Error('offline'))
  await render()
  expect(wrapper.get('.channel-tile:last-child').text()).toContain('待确认')
  expect(wrapper.text()).not.toContain('内测期间')
  await click('重试')
  expect(wrapper.get('.channel-tile:last-child').text()).toContain('暂未开放')
})
it('邮件服务关闭时，直接访问找回页面也不会展示可提交的表单', async () => {
  state.route.query = { mode: 'forgot' }
  publicApi.config.mockResolvedValue({ auth_password_only: true, password_reset_available: false })
  await render()
  expect(wrapper.find('form').exists()).toBe(false)
  expect(wrapper.get('.recovery-unavailable [role="status"]').text()).toContain('暂不可用')
  await click('返回邮箱登录')
  expect(wrapper.find('#auth-password').exists()).toBe(true)
  expect(wrapper.find('form .forgot-btn').exists()).toBe(false)
})
it('密码登录复用真实账号动作并返回原目标页面，可切换密码可见性', async () => {
  await render()
  await click('账号密码')
  await wrapper.get('#auth-email').setValue('USER@EXAMPLE.COM')
  await wrapper.get('#auth-password').setValue('Password2026')
  expect(wrapper.find('#auth-agree').exists()).toBe(false)
  await wrapper.get('button[aria-label="显示密码"]').trigger('click')
  expect(wrapper.get('#auth-password').attributes('type')).toBe('text')
  await submit()
  expect(state.auth.login).toHaveBeenCalledExactlyOnceWith('user@example.com', 'Password2026', true)
  expect(state.replace).toHaveBeenCalledWith('/rooms/1')
})
it('可取消保持登录，密码登录参数传 false', async () => {
  await render()
  await click('账号密码')
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-password').setValue('Password2026')
  const remember = wrapper.get('#auth-remember')
  expect(remember.element.checked).toBe(true)
  await remember.setValue(false)
  await submit()
  expect(state.auth.login).toHaveBeenCalledExactlyOnceWith(
    'user@example.com',
    'Password2026',
    false,
  )
})
it('验证码登录必须手动同意协议，确认后传给原账号接口', async () => {
  await render()
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await submit()
  expect(state.auth.emailLogin).not.toHaveBeenCalled()
  expect(wrapper.get('[role="alert"]').text()).toContain('同意')
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(state.auth.emailLogin).toHaveBeenCalledExactlyOnceWith({
    registration_mode: 'confirm_only',
    email: 'user@example.com',
    code: '123456',
    accepted_terms: true,
    document_set_id: 'a'.repeat(64),
    remember: true,
  })
})
it('注册校验确认密码，保留昵称、邀请码与邮箱验证参数', async () => {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    enabled_auth_channels: ['email'],
    registration_open: true,
  })
  await render()
  await click('注册')
  await wrapper.get('#auth-email').setValue('new@example.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await wrapper.get('#auth-nickname').setValue('新研友')
  await wrapper.get('#auth-invite').setValue('invite001')
  await wrapper.get('#auth-password').setValue('Password2026')
  await wrapper.get('#auth-confirm').setValue('different')
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(state.auth.register).not.toHaveBeenCalled()
  expect(wrapper.get('[role="alert"]').text()).toContain('不一致')
  await wrapper.get('#auth-confirm').setValue('Password2026')
  await submit()
  expect(state.auth.register).toHaveBeenCalledExactlyOnceWith({
    email: 'new@example.com',
    code: '123456',
    password: 'Password2026',
    nickname: '新研友',
    invite_code: 'INVITE001',
    accepted_terms: true,
    document_set_id: 'a'.repeat(64),
  })
})
it('找回密码的两次输入不一致时禁止请求，相同时重置并返回登录', async () => {
  await render()
  await click('账号密码')
  await wrapper.get('.forgot-btn').trigger('click')
  await flushPromises()
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await wrapper.get('#auth-password').setValue('NewPassword2026')
  await wrapper.get('#auth-confirm').setValue('mismatch')
  await submit()
  expect(authApi.resetPassword).not.toHaveBeenCalled()
  expect(wrapper.get('[role="alert"]').text()).toContain('不一致')
  await wrapper.get('#auth-confirm').setValue('NewPassword2026')
  await submit()
  expect(authApi.resetPassword).toHaveBeenCalledExactlyOnceWith({
    email: 'user@example.com',
    code: '123456',
    password: 'NewPassword2026',
  })
  expect(wrapper.get('#auth-heading').text()).toBe('欢迎回来')
  expect(wrapper.get('[role="status"]').text()).toContain('密码已重置')
  expect(wrapper.get('#auth-password').element.value).toBe('')
  expect(wrapper.find('#auth-email-code').exists()).toBe(false)
})
it('手机号入口有独立协议、成功与失败提示，不依赖先去邮箱页勾选', async () => {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    enabled_auth_channels: ['email', 'phone'],
  })
  await render()
  await click('手机号')
  await wrapper.get('#auth-phone').setValue('13800138000')
  await wrapper.get('#auth-phone-code').setValue('123456')
  await submit()
  expect(state.auth.phoneLogin).not.toHaveBeenCalled()
  expect(wrapper.get('[role="alert"]').text()).toContain('同意')
  await wrapper.get('#auth-agree').setValue(true)
  state.auth.phoneLogin.mockRejectedValueOnce(new Error('验证码已过期'))
  await submit()
  expect(wrapper.get('[role="alert"]').text()).toContain('验证码已过期')
  await submit()
  expect(state.auth.phoneLogin).toHaveBeenLastCalledWith('13800138000', '123456', true)
  expect(state.replace).toHaveBeenCalledWith('/rooms/1')
})
it('验证码发送进行中禁止重复请求，失败后可以重试', async () => {
  let reject
  authApi.sendCode.mockImplementationOnce(
    () =>
      new Promise((_, fail) => {
        reject = fail
      }),
  )
  await render()
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('.ghost-btn').trigger('click')
  await wrapper.get('.ghost-btn').trigger('click')
  expect(authApi.sendCode).toHaveBeenCalledTimes(1)
  expect(wrapper.get('.ghost-btn').attributes('disabled')).toBeDefined()
  reject(new Error('邮件暂时不可用'))
  await flushPromises()
  expect(wrapper.get('.ghost-btn').attributes('disabled')).toBeUndefined()
  expect(wrapper.get('[role="alert"]').text()).toContain('邮件暂时不可用')
})
it('关闭注册时，地址栏mode=register也不出现注册表单或邀请码绕过提示', async () => {
  state.route.query.mode = 'register'
  await render()
  expect(wrapper.find('#auth-nickname').exists()).toBe(false)
  expect(wrapper.find('.tabs').exists()).toBe(false)
  expect(wrapper.get('.admission-note').text()).toContain('等待开放注册')
  expect(wrapper.text()).not.toContain('或使用注册邀请码')
})
it('公共配置失败时不开放注册，重试成功后才显示真实入口', async () => {
  publicApi.config.mockRejectedValueOnce(new Error('offline'))
  await render()
  expect(wrapper.find('.tabs').exists()).toBe(false)
  publicApi.config.mockResolvedValueOnce({
    auth_password_only: false,
    enabled_auth_channels: ['email'],
    registration_open: true,
  })
  await click('重试')
  expect(wrapper.find('.tabs').exists()).toBe(true)
  await click('注册')
  expect(wrapper.find('#auth-nickname').exists()).toBe(true)
})
it('协议使用可键盘操作的按钮，并实际打开对应条款', async () => {
  await render()
  await click('隐私政策')
  expect(wrapper.get('dialog[open]').text()).toContain('隐私政策内容')
  await click('关闭')
  expect(wrapper.find('dialog[open]').exists()).toBe(false)
})
it('切到密码登录后仍能同意已开放第三方渠道所需的协议', async () => {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    email_code_available: true,
    enabled_auth_channels: ['email', 'qq'],
  })
  authApi.oauthAuthorize.mockResolvedValue({})
  await render()
  await click('账号密码')
  await click('QQ')
  expect(authApi.oauthAuthorize).not.toHaveBeenCalled()
  expect(wrapper.find('#auth-agree').exists()).toBe(true)
  await wrapper.get('#auth-agree').setValue(true)
  await click('QQ')
  expect(authApi.oauthAuthorize).toHaveBeenCalledExactlyOnceWith('qq', true)
})
it('登录进行中不能重复提交或切换注册', async () => {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    email_code_available: true,
    enabled_auth_channels: ['email'],
    registration_open: true,
  })
  let resolve
  state.auth.login.mockImplementationOnce(
    () =>
      new Promise((done) => {
        resolve = done
      }),
  )
  await render()
  await click('账号密码')
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-password').setValue('Password2026')
  await wrapper.get('form').trigger('submit')
  await wrapper.get('form').trigger('submit')
  await click('注册')
  expect(state.auth.login).toHaveBeenCalledTimes(1)
  expect(wrapper.get('#auth-heading').text()).toBe('欢迎回来')
  resolve()
  await flushPromises()
})
it('忘记密码入口在登录页醒目展示，点击后走通一次完整找回流程', async () => {
  await render()
  await click('账号密码')
  // 醒目入口：登录按钮下方整宽按钮，不是藏在密码行里的小字链接
  const forgotBtn = wrapper.get('.forgot-btn')
  expect(forgotBtn.text()).toContain('忘记密码')
  expect(forgotBtn.attributes('type')).toBe('button')
  await forgotBtn.trigger('click')
  await flushPromises()
  expect(wrapper.get('#auth-heading').text()).toBe('找回密码')
  await wrapper.get('#auth-email').setValue('user@example.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await wrapper.get('#auth-password').setValue('NewPassword2026')
  await wrapper.get('#auth-confirm').setValue('NewPassword2026')
  await submit()
  expect(authApi.resetPassword).toHaveBeenCalledExactlyOnceWith({
    email: 'user@example.com',
    code: '123456',
    password: 'NewPassword2026',
  })
  expect(wrapper.get('#auth-heading').text()).toBe('欢迎回来')
  expect(wrapper.get('[role="status"]').text()).toContain('密码已重置')
})

it('协议版本冲突会清除勾选，重新读取之后必须由本人再次确认', async () => {
  await render()
  await wrapper.get('#auth-email').setValue('fixture@qq.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await wrapper.get('#auth-agree').setValue(true)
  publicApi.legal.mockResolvedValueOnce({ version: 'new-edition', document_set_id: 'b'.repeat(64) })
  state.auth.emailLogin.mockRejectedValueOnce(
    Object.assign(new Error('请重新阅读'), { code: 40972 }),
  )
  await submit()
  expect(wrapper.get('#auth-agree').element.checked).toBe(false)
  expect(wrapper.text()).toContain('new-edition')
  await submit()
  expect(state.auth.emailLogin).toHaveBeenCalledTimes(1)
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(state.auth.emailLogin.mock.lastCall[0].document_set_id).toBe('b'.repeat(64))
})

it.each([true, false, undefined])(
  'shows a registration domain hint only for a confirmed QQ-only rule (%s)',
  async (rule) => {
    state.route.query = { mode: 'register' }
    publicApi.config.mockResolvedValue({
      registration_open: true,
      auth_password_only: false,
      qq_email_registration_only: rule,
    })
    await render()
    expect(wrapper.find('#qq-registration-rule').exists()).toBe(rule === true)
    expect(wrapper.get('#auth-email').attributes('aria-describedby')).toBe(
      rule === true ? 'qq-registration-rule' : undefined,
    )
  },
)

const ticket = 'x'.repeat(43)
async function pendingRegistration() {
  publicApi.config.mockResolvedValue({
    auth_password_only: false,
    email_code_available: true,
    registration_open: true,
    enabled_auth_channels: ['email', 'wechat'],
  })
  state.auth.emailLogin.mockRejectedValueOnce(
    Object.assign(new Error('先确认'), { code: 40973, data: { intent_ticket: ticket } }),
  )
  await render()
  await wrapper.get('#auth-email').setValue('FIRST@example.com')
  await wrapper.get('#auth-email-code').setValue('123456')
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(state.replace).not.toHaveBeenCalled()
  expect(wrapper.get('#auth-agree').element.checked).toBe(false)
  expect(wrapper.find('#auth-email-code').exists()).toBe(false)
  expect(wrapper.find('.tp-btn').exists()).toBe(false)
  expect(wrapper.text()).toContain('不会继承')
  expect(wrapper.text()).not.toContain(ticket)
}
it('验证码通过后仍需单独选择注册和重新同意', async () => {
  await pendingRegistration()
  await submit()
  expect(state.auth.confirmEmailRegistration).not.toHaveBeenCalled()
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(state.auth.confirmEmailRegistration).toHaveBeenCalledExactlyOnceWith({
    email: 'first@example.com',
    intent_ticket: ticket,
    confirm_registration: true,
    accepted_terms: true,
    document_set_id: 'a'.repeat(64),
    remember: true,
  })
  expect(state.replace).toHaveBeenCalledWith('/rooms/1')
})
it('取消意向后停留在登录页，清除验证码与勾选', async () => {
  await pendingRegistration()
  await click('取消注册，返回登录')
  expect(authApi.cancelEmailRegistration).toHaveBeenCalledExactlyOnceWith({
    email: 'first@example.com',
    intent_ticket: ticket,
  })
  expect(wrapper.get('#auth-email-code').element.value).toBe('')
  expect(wrapper.get('#auth-agree').element.checked).toBe(false)
  expect(state.auth.confirmEmailRegistration).not.toHaveBeenCalled()
  expect(state.replace).not.toHaveBeenCalled()
})
it.each([40901, 40972, 40974, 40975])('失效/已消费的意向不能继续提交：%i', async (code) => {
  await pendingRegistration()
  state.auth.confirmEmailRegistration.mockRejectedValueOnce(
    Object.assign(new Error('重新验证'), { code }),
  )
  await wrapper.get('#auth-agree').setValue(true)
  await submit()
  expect(wrapper.get('#auth-email-code').element.value).toBe('')
  expect(wrapper.get('#auth-agree').element.checked).toBe(false)
  expect(wrapper.get('[role=alert]').text()).toContain('重新验证')
  expect(state.replace).not.toHaveBeenCalled()
})
