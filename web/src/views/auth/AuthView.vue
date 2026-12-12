<script setup>
import { computed, reactive, ref, nextTick, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { GUEST_TASK_PATH } from '../../router/access'
import { useAuthStore } from '../../stores/auth'
import { useAppearanceStore } from '../../stores/appearance'
import { authApi, publicApi } from '../../api'
import { initSyncForUser } from '../../sync/engine'
import MoreLoginDialog from '../../components/MoreLoginDialog.vue'
import LoginBrandScene from '../../components/LoginBrandScene.vue'
import { Github, Smartphone, ArrowLeft, ArrowUpRight, Eye, EyeOff } from 'lucide-vue-next'

const WECHAT_PATH =
  'M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 0 1 .213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 0 0 .167-.054l1.903-1.114a.864.864 0 0 1 .717-.098 10.16 10.16 0 0 0 2.837.403c.276 0 .543-.027.811-.05-.857-2.578.157-4.972 1.932-6.446 1.703-1.415 3.882-1.98 5.853-1.838-.576-3.583-4.196-6.348-8.596-6.348zM5.785 5.991c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 0 1-1.162 1.178A1.17 1.17 0 0 1 4.623 7.17c0-.651.52-1.18 1.162-1.18zm5.813 0c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 0 1-1.162 1.178 1.17 1.17 0 0 1-1.162-1.178c0-.651.52-1.18 1.162-1.18zm5.34 2.867c-1.797-.052-3.746.512-5.28 1.786-1.72 1.428-2.687 3.72-1.78 6.22.942 2.453 3.666 4.229 6.884 4.229.826 0 1.622-.12 2.361-.336a.722.722 0 0 1 .598.082l1.584.926a.272.272 0 0 0 .14.047c.134 0 .24-.111.24-.247 0-.06-.023-.12-.038-.177l-.327-1.233a.582.582 0 0 1-.023-.156.49.49 0 0 1 .201-.398C23.024 18.48 24 16.82 24 14.98c0-3.21-2.931-5.837-6.656-6.088V8.89c-.135-.01-.27-.027-.407-.03zm-2.53 3.274c.535 0 .969.44.969.982a.976.976 0 0 1-.969.983.976.976 0 0 1-.969-.983c0-.542.434-.982.97-.982zm4.844 0c.535 0 .969.44.969.982a.976.976 0 0 1-.969.983.976.976 0 0 1-.969-.983c0-.542.434-.982.969-.982z'
const QQ_PATH =
  'M21.395 15.035a40 40 0 0 0-.803-2.264l-1.079-2.695c.001-.032.014-.562.014-.836C19.526 4.632 17.351 0 12 0S4.474 4.632 4.474 9.241c0 .274.013.804.014.836l-1.08 2.695a39 39 0 0 0-.802 2.264c-1.021 3.283-.69 4.643-.438 4.673.54.065 2.103-2.472 2.103-2.472 0 1.469.756 3.387 2.394 4.771-.612.188-1.363.479-1.845.835-.434.32-.379.646-.301.778.343.578 5.883.369 7.482.189 1.6.18 7.14.389 7.483-.189.078-.132.132-.458-.301-.778-.483-.356-1.233-.646-1.846-.836 1.637-1.384 2.393-3.302 2.393-4.771 0 0 1.563 2.537 2.103 2.472.251-.03.581-1.39-.438-4.673'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const appearance = useAppearanceStore()
const mode = ref(route.query.mode === 'forgot' ? 'forgot' : 'login')
const passwordOnly = ref(true) // 配置未到达或读取失败时，默认只开放密码登录。
const emailCodeAvailable = ref(false)
const passwordResetAvailable = ref(true)
const configLoading = ref(true)
const loginMode = ref('password') // code | password
const loading = ref(false)
const error = ref('')
const info = ref('')
const codeSending = ref(false)
const passwordVisible = ref(false)
const registrationOpen = ref(null)
const qqRegistrationOnly = ref(false)
const configError = ref(false)
let alive = true
// 登录与首次注册是两个动作。短时意向只存当前页面内存，绝不写入 URL 或本地库。
let registrationIntent = null
const registrationHeading = ref(null)
function clearRegistration() {
  if (!registrationIntent) return
  registrationIntent = null
  form.accepted = false
  form.code = ''
  mode.value = 'login'
}

async function cancelRegistration() {
  if (loading.value || !registrationIntent) return
  const intent = registrationIntent
  clearRegistration()
  loading.value = true
  error.value = ''
  info.value = ''
  try {
    await authApi.cancelEmailRegistration(intent)
    info.value = '已取消注册。再次验证请重新获取验证码。'
  } catch (e) {
    error.value =
      e.code === 40974 ? e.message : '已退出确认。若曾提交注册，请重新验证邮箱查看结果。'
  } finally {
    loading.value = false
  }
}
const redirectTarget = computed(() =>
  typeof route.query.redirect === 'string' &&
  route.query.redirect.startsWith('/') &&
  !route.query.redirect.startsWith('//')
    ? route.query.redirect
    : '/',
)
const form = reactive({
  email: '',
  password: '',
  confirm: '',
  nickname: '',
  invite_code: '',
  code: '',
  phone: '',
  accepted: false,
  remember: true,
})

const channels = ref(['email'])
const thirdProviders = [
  { id: 'github', label: 'GitHub', color: '#181717' },
  { id: 'wechat', label: '微信', color: '#07C160' },
  { id: 'qq', label: 'QQ', color: '#12B7F5' },
  { id: 'phone', label: '手机号', color: '#4f46e5' },
]
const availableProviders = computed(() =>
  passwordOnly.value ? [] : thirdProviders.filter((provider) => hasChannel(provider.id)),
)
function hasChannel(id) {
  return channels.value.includes(id)
}

const loginMethods = computed(() => {
  const thirdPartyIds = new Set(availableProviders.value.map(({ id }) => id))
  const alternatives = configLoading.value || configError.value ? '待确认' : '暂未开放'
  return [
    ['邮箱验证码', emailCodeAvailable.value],
    ['邮箱密码', true],
    ['手机号验证码', thirdPartyIds.has('phone')],
    ['手机号密码', false],
    ['微信', thirdPartyIds.has('wechat')],
    ['QQ', thirdPartyIds.has('qq')],
    ['抖音', false],
    ['Google', false],
    ['Microsoft', false],
    ['Apple', false],
    ['GitHub', thirdPartyIds.has('github')],
    ['微博', false],
    ['Passkey', false],
  ].map(([label, available]) => ({ label, available, status: available ? '可用' : alternatives }))
})

function chooseLoginMethod(label) {
  if (label === '邮箱密码') return usePasswordLogin()
  if (label === '邮箱验证码' && emailCodeAvailable.value) return useCodeLogin()
  const provider = availableProviders.value.find(
    (item) => (item.id === 'phone' ? '手机号验证码' : item.label) === label,
  )
  if (provider) return thirdParty(provider.id)
}

async function finishOAuth(ticket) {
  if (passwordOnly.value) {
    error.value = '内测期间仅支持账号密码登录'
    return
  }
  try {
    await auth.exchangeOAuth(ticket)
    await initSyncForUser()
    router.replace(redirectTarget.value)
  } catch (e) {
    error.value = e.message
  }
}

async function thirdParty(id) {
  if (loading.value) return
  error.value = ''
  info.value = ''
  if (passwordOnly.value || !hasChannel(id)) {
    const name = thirdProviders.find((p) => p.id === id)?.label || '该方式'
    error.value = `${name}登录暂未开放`
    return
  }
  if (id === 'phone') {
    mode.value = 'phone'
    return
  }
  if (!form.accepted) {
    error.value = '请先阅读并同意用户协议与隐私政策'
    return
  }
  loading.value = true
  try {
    const data = await authApi.oauthAuthorize(id, form.accepted)
    if (data.url) window.location.href = data.url
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function sendPhoneCode() {
  error.value = ''
  info.value = ''
  if (!/^1[3-9]\d{9}$/.test(form.phone.trim())) {
    error.value = '请输入正确的手机号'
    return
  }
  if (codeSending.value || countdown.value > 0) return
  codeSending.value = true
  try {
    await authApi.phoneSendCode(form.phone.trim())
    info.value = '验证码已发送'
    startCountdown()
  } catch (e) {
    error.value = e.message
  } finally {
    codeSending.value = false
  }
}

async function verifyPhone() {
  error.value = ''
  loading.value = true
  try {
    if (!form.accepted) {
      error.value = '请先阅读并同意用户协议与隐私政策'
      return
    }
    await auth.phoneLogin(form.phone.trim(), form.code, form.accepted)
    await initSyncForUser()
    router.replace(redirectTarget.value)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

const countdown = ref(0)
let timer = null
function startCountdown() {
  clearInterval(timer)
  countdown.value = 60
  timer = setInterval(() => {
    countdown.value -= 1
    if (countdown.value <= 0) clearInterval(timer)
  }, 1000)
}
onUnmounted(() => {
  alive = false
  window.removeEventListener('pagehide', clearRegistration)
  clearRegistration()
  clearInterval(timer)
})

async function sendCode(scene) {
  error.value = ''
  info.value = ''
  if (scene === 'register' && registrationOpen.value !== true) {
    error.value = '注册暂未开放，请等待开放注册'
    return
  }
  if (scene === 'reset' && !passwordResetAvailable.value) return
  if (!/^[^\s@<>]+@[^\s@<>]+\.[a-z]{2,}$/i.test(form.email)) {
    error.value = '请先输入正确的邮箱'
    return
  }
  if (codeSending.value || countdown.value > 0) return
  codeSending.value = true
  try {
    await authApi.sendCode(form.email.trim().toLowerCase(), scene)
    info.value = '验证码已发送，请查收邮件并检查垃圾邮件箱。'
    startCountdown()
  } catch (e) {
    error.value = e.message
  } finally {
    codeSending.value = false
  }
}

async function submit() {
  if (loading.value) return
  error.value = ''
  info.value = ''
  loading.value = true
  try {
    if (['register', 'forgot'].includes(mode.value) && form.password !== form.confirm) {
      error.value = '两次输入的密码不一致'
      return
    }
    if (mode.value === 'phone') {
      loading.value = false
      await verifyPhone()
      return
    }
    if (mode.value === 'login') {
      if (loginMode.value === 'code') {
        if (!form.accepted) {
          error.value = '请先阅读并同意用户协议与隐私政策'
          loading.value = false
          return
        }
        await auth.emailLogin({
          registration_mode: 'confirm_only',
          email: form.email.trim().toLowerCase(),
          code: form.code,
          accepted_terms: true,
          document_set_id: legal.value?.document_set_id,
          remember: form.remember,
        })
      } else {
        await auth.login(form.email.trim().toLowerCase(), form.password, form.remember)
      }
    } else if (mode.value === 'confirm') {
      if (!registrationIntent || !form.accepted || !legal.value?.document_set_id) {
        error.value = '创建新账号前，请重新阅读并同意协议'
        return
      }
      await auth.confirmEmailRegistration({
        ...registrationIntent,
        confirm_registration: true,
        accepted_terms: true,
        document_set_id: legal.value.document_set_id,
        remember: form.remember,
      })
      clearRegistration()
    } else if (mode.value === 'register') {
      if (registrationOpen.value !== true) {
        error.value = '注册暂未开放，请等待开放注册'
        return
      }
      if (!form.accepted) {
        error.value = '请先阅读并同意用户协议与隐私政策'
        loading.value = false
        return
      }
      await auth.register({
        email: form.email.trim().toLowerCase(),
        code: form.code,
        password: form.password,
        nickname: form.nickname.trim(),
        invite_code: form.invite_code.trim().toUpperCase(),
        accepted_terms: true,
        document_set_id: legal.value?.document_set_id,
      })
    } else {
      if (!passwordResetAvailable.value) return
      await authApi.resetPassword({
        email: form.email.trim().toLowerCase(),
        code: form.code,
        password: form.password,
      })
      mode.value = 'login'
      loginMode.value = 'password'
      passwordVisible.value = false
      form.code = ''
      form.password = ''
      form.confirm = ''
      info.value = '密码已重置，请用新密码登录'
      loading.value = false
      return
    }
    await initSyncForUser()
    router.replace(redirectTarget.value)
  } catch (e) {
    if (!alive) return
    if (
      isCodeLogin.value &&
      e.code === 40973 &&
      registrationOpen.value === true &&
      /^[A-Za-z0-9_-]{43}$/.test(e.data?.intent_ticket)
    ) {
      registrationIntent = {
        email: form.email.trim().toLowerCase(),
        intent_ticket: e.data.intent_ticket,
      }
      form.code = ''
      form.accepted = false
      mode.value = 'confirm'
      await nextTick()
      registrationHeading.value?.focus()
      return
    }
    error.value = e.message
    if (
      mode.value === 'confirm' &&
      ([40901, 40972, 40974, 40975].includes(e.code) || e.status === 403)
    )
      clearRegistration()
    if (e.code === 40972) {
      form.accepted = false
      legal.value = null
      await loadLegal()
    }
  } finally {
    loading.value = false
  }
}

function switchMode(m) {
  if (loading.value) return
  if (m === 'forgot' && !passwordResetAvailable.value) return
  if (m === 'register' && registrationOpen.value !== true) {
    error.value = '注册暂未开放，请等待开放注册'
    return
  }
  mode.value = m
  error.value = ''
  info.value = ''
  passwordVisible.value = false
  if (m === 'login')
    loginMode.value = passwordOnly.value || !emailCodeAvailable.value ? 'password' : 'code'
}

const isCodeLogin = computed(() => mode.value === 'login' && loginMode.value === 'code')
const isPasswordField = computed(
  () => ['register', 'forgot'].includes(mode.value) || loginMode.value === 'password',
)
const showAgree = computed(
  () =>
    mode.value === 'register' ||
    mode.value === 'confirm' ||
    mode.value === 'phone' ||
    isCodeLogin.value ||
    (mode.value === 'login' &&
      availableProviders.value.some((provider) => provider.id !== 'phone')),
)
const submitLabel = computed(() => {
  if (mode.value === 'login') return isCodeLogin.value ? '验证并登录' : '登录'
  if (mode.value === 'phone') return '验证手机号并登录'
  if (mode.value === 'confirm') return '确认创建新账号'
  return mode.value === 'register' ? '创建账号' : '重置密码'
})
const heading = computed(
  () =>
    ({
      login: '欢迎回来',
      confirm: '要创建新账号吗？',
      register: '创建学习账号',
      forgot: '找回密码',
      phone: '手机号登录',
    })[mode.value],
)
const description = computed(
  () =>
    ({
      login: '登录后继续你的学习计划。',
      confirm: '邮箱已验证，尚未注册。请在 5 分钟内确认。',
      register: '创建账号，把学习计划和每次进步留下来。',
      forgot: '使用账号邮箱验证身份，设置新的密码。',
      phone: '使用已开通的手机号渠道验证身份。',
    })[mode.value],
)
const codeLoginHint = computed(() =>
  registrationOpen.value === true
    ? '首次使用需另行确认注册，验证邮箱不会自动建号。'
    : registrationOpen.value === false
      ? '仅限已有账号登录。'
      : '使用已有账号的邮箱接收验证码。',
)
// The browser owns modal focus containment, Escape, and focus restoration.
const legalDialog = ref(null)
const legal = ref(null)
const legalBusy = ref(false)
const legalTab = ref('terms')
async function loadLegal() {
  if (legal.value || legalBusy.value) return
  legalBusy.value = true
  try {
    legal.value = await publicApi.legal()
  } catch {
    // Keep the unavailable state visible and allow a later retry.
  } finally {
    legalBusy.value = false
  }
}
async function openLegal(tab) {
  legalTab.value = tab
  await nextTick()
  if (!legalDialog.value?.open) legalDialog.value?.showModal()
  await loadLegal()
}
function closeLegal() {
  legalDialog.value?.close()
}
function dismissLegalBackdrop(event) {
  const bounds = event.currentTarget.getBoundingClientRect()
  if (
    event.clientX < bounds.left ||
    event.clientX > bounds.right ||
    event.clientY < bounds.top ||
    event.clientY > bounds.bottom
  )
    closeLegal()
}
async function loadPublicConfig() {
  configLoading.value = true
  configError.value = false
  try {
    const cfg = await publicApi.config()
    if (!alive) return
    qqRegistrationOnly.value = cfg.qq_email_registration_only === true
    passwordOnly.value = cfg.auth_password_only !== false
    emailCodeAvailable.value = !passwordOnly.value && cfg.email_code_available === true
    passwordResetAvailable.value = cfg.password_reset_available !== false
    if (!emailCodeAvailable.value) loginMode.value = 'password'
    else if (!loading.value && !form.password && document.activeElement?.id !== 'auth-password')
      loginMode.value = 'code'
    if (Array.isArray(cfg.enabled_auth_channels)) channels.value = cfg.enabled_auth_channels
    registrationOpen.value = !passwordOnly.value && cfg.registration_open === true
    if (registrationOpen.value && route.query.mode === 'register' && mode.value === 'login')
      mode.value = 'register'
    if (!registrationOpen.value && mode.value === 'register') switchMode('login')
  } catch {
    if (alive) {
      configError.value = true
      registrationOpen.value = null
      passwordOnly.value = true
      emailCodeAvailable.value = false
      passwordResetAvailable.value = true
      loginMode.value = 'password'
    }
  } finally {
    if (alive) configLoading.value = false
  }
}
onMounted(async () => {
  window.addEventListener('pagehide', clearRegistration)
  void loadLegal()
  await loadPublicConfig()
  if (route.query.oauth_ticket) {
    await finishOAuth(String(route.query.oauth_ticket))
  }
})
function useCodeLogin() {
  loginMode.value = 'code'
  error.value = ''
  info.value = ''
}
function usePasswordLogin() {
  loginMode.value = 'password'
  error.value = ''
  info.value = ''
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-window">
      <div class="auth-layout">
        <aside class="auth-intro" :aria-label="`关于${appearance.config.brand_name}`">
          <LoginBrandScene :name="appearance.config.brand_name" />
        </aside>

        <section class="auth-form-area" aria-labelledby="auth-heading">
          <div class="mobile-brand">
            <LoginBrandScene :name="appearance.config.brand_name" compact />
          </div>
          <div class="auth-card">
            <header class="form-heading">
              <h1 id="auth-heading" ref="registrationHeading" tabindex="-1">{{ heading }}</h1>
              <p>{{ description }}</p>
            </header>
            <p v-if="configLoading" class="admission-note" role="status">正在确认登录方式…</p>
            <div
              v-if="registrationOpen === true && mode !== 'confirm'"
              class="tabs"
              aria-label="账号入口"
            >
              <button
                type="button"
                :disabled="loading"
                :aria-pressed="mode === 'login' || mode === 'forgot' || mode === 'phone'"
                :class="{ active: mode !== 'register' }"
                @click="switchMode('login')"
              >
                登录
              </button>
              <button
                type="button"
                :disabled="loading"
                :aria-pressed="mode === 'register'"
                :class="{ active: mode === 'register' }"
                @click="switchMode('register')"
              >
                注册
              </button>
            </div>

            <div
              v-if="mode === 'login' && emailCodeAvailable"
              class="mode-switch"
              aria-label="登录方式"
            >
              <button
                type="button"
                :disabled="loading"
                :aria-pressed="loginMode === 'code'"
                :class="{ on: loginMode === 'code' }"
                @click="useCodeLogin"
              >
                邮箱验证码
              </button>
              <button
                type="button"
                :disabled="loading"
                :aria-pressed="loginMode === 'password'"
                :class="{ on: loginMode === 'password' }"
                @click="usePasswordLogin"
              >
                账号密码
              </button>
            </div>

            <div v-if="mode === 'forgot' && !passwordResetAvailable" class="recovery-unavailable">
              <p class="info" role="status">邮箱找回服务暂不可用，请联系管理员。</p>
              <button type="button" class="forgot-btn" @click="switchMode('login')">
                <ArrowLeft :size="14" />返回邮箱登录
              </button>
            </div>
            <form v-else class="form" :aria-busy="loading" @submit.prevent="submit">
              <template v-if="mode === 'confirm'">
                <p class="info" role="status">已验证邮箱：{{ form.email }}</p>
                <p class="admission-note">
                  新账号不会继承旧账号的学习记录或会员权益。已有账号请取消注册，使用原账号登录。若原登录方式已停用，请先联系管理员核实迁移方式，切勿提供密码或验证码。
                </p>
              </template>
              <template v-else-if="mode !== 'phone'">
                <label class="field" for="auth-email"
                  ><span>邮箱</span
                  ><input
                    id="auth-email"
                    v-model="form.email"
                    name="email"
                    type="email"
                    autocomplete="username"
                    autocapitalize="none"
                    spellcheck="false"
                    required
                    :disabled="loading"
                    placeholder="请输入账号邮箱"
                    :aria-describedby="
                      mode === 'register' && qqRegistrationOnly ? 'qq-registration-rule' : undefined
                    "
                  /><small
                    v-if="mode === 'register' && qqRegistrationOnly"
                    id="qq-registration-rule"
                    class="field-hint"
                    >注册请使用 QQ 邮箱（@qq.com）。</small
                  ></label
                >
                <template v-if="mode === 'register'">
                  <label class="field" for="auth-nickname"
                    ><span>昵称</span
                    ><input
                      id="auth-nickname"
                      v-model="form.nickname"
                      name="nickname"
                      autocomplete="nickname"
                      maxlength="40"
                      required
                      :disabled="loading"
                      placeholder="希望研友怎么称呼你"
                  /></label>
                  <label class="field" for="auth-invite"
                    ><span>注册 / VIP 邀请码 <small>如有请填写</small></span
                    ><input
                      id="auth-invite"
                      v-model="form.invite_code"
                      name="invite_code"
                      maxlength="16"
                      :disabled="loading"
                      placeholder="没有可留空"
                    /><small class="field-hint">小组邀请需要在登录后单独申请。</small></label
                  >
                </template>
                <div
                  v-if="isCodeLogin || mode === 'register' || mode === 'forgot'"
                  class="field code-field"
                >
                  <label for="auth-email-code">邮箱验证码</label>
                  <div class="code-row">
                    <input
                      id="auth-email-code"
                      v-model="form.code"
                      name="email_code"
                      inputmode="numeric"
                      autocomplete="one-time-code"
                      pattern="[0-9]{6}"
                      maxlength="6"
                      required
                      :disabled="loading"
                      placeholder="输入 6 位验证码"
                    />
                    <button
                      type="button"
                      class="ghost-btn"
                      :disabled="codeSending || countdown > 0 || loading"
                      @click="
                        sendCode(
                          mode === 'register' ? 'register' : mode === 'forgot' ? 'reset' : 'login',
                        )
                      "
                    >
                      {{
                        codeSending
                          ? '发送中…'
                          : countdown > 0
                            ? `${countdown} 秒后重发`
                            : '获取验证码'
                      }}
                    </button>
                  </div>
                </div>
                <div v-if="isPasswordField" class="field">
                  <div class="field-top">
                    <label for="auth-password">{{ mode === 'forgot' ? '新密码' : '密码' }}</label>
                  </div>
                  <div class="password-row">
                    <input
                      id="auth-password"
                      v-model="form.password"
                      name="password"
                      :type="passwordVisible ? 'text' : 'password'"
                      :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
                      maxlength="64"
                      required
                      :disabled="loading"
                      :placeholder="mode === 'login' ? '请输入密码' : '8–64 位，包含字母和数字'"
                    /><button
                      type="button"
                      class="password-visibility"
                      :disabled="loading"
                      :aria-label="passwordVisible ? '隐藏密码' : '显示密码'"
                      :aria-pressed="passwordVisible"
                      @click="passwordVisible = !passwordVisible"
                    >
                      <component :is="passwordVisible ? EyeOff : Eye" :size="18" />
                    </button>
                  </div>
                </div>
                <label
                  v-if="mode === 'register' || mode === 'forgot'"
                  class="field"
                  for="auth-confirm"
                  ><span>确认密码</span
                  ><input
                    id="auth-confirm"
                    v-model="form.confirm"
                    name="confirm_password"
                    type="password"
                    autocomplete="new-password"
                    maxlength="64"
                    required
                    :disabled="loading"
                    placeholder="再输入一次密码"
                /></label>
              </template>
              <template v-else>
                <label class="field" for="auth-phone"
                  ><span>手机号</span
                  ><input
                    id="auth-phone"
                    v-model="form.phone"
                    name="phone"
                    type="tel"
                    autocomplete="tel-national"
                    inputmode="numeric"
                    pattern="1[3-9][0-9]{9}"
                    maxlength="11"
                    required
                    :disabled="loading"
                    placeholder="请输入 11 位手机号"
                /></label>
                <div class="field code-field">
                  <label for="auth-phone-code">短信验证码</label>
                  <div class="code-row">
                    <input
                      id="auth-phone-code"
                      v-model="form.code"
                      name="phone_code"
                      inputmode="numeric"
                      autocomplete="one-time-code"
                      pattern="[0-9]{6}"
                      maxlength="6"
                      required
                      :disabled="loading"
                      placeholder="输入 6 位验证码"
                    /><button
                      type="button"
                      class="ghost-btn"
                      :disabled="codeSending || countdown > 0 || loading"
                      @click="sendPhoneCode"
                    >
                      {{
                        codeSending
                          ? '发送中…'
                          : countdown > 0
                            ? `${countdown} 秒后重发`
                            : '获取验证码'
                      }}
                    </button>
                  </div>
                </div>
              </template>

              <div v-if="showAgree" class="agree">
                <input
                  id="auth-agree"
                  v-model="form.accepted"
                  type="checkbox"
                  :disabled="loading || !legal?.document_set_id"
                />
                <div>
                  <label for="auth-agree">{{
                    mode === 'login' && !isCodeLogin
                      ? '使用第三方登录前请阅读并同意'
                      : '我已阅读并同意'
                  }}</label><button type="button" class="legal-link" @click="openLegal('terms')">
                    用户协议</button
                  >、<button type="button" class="legal-link" @click="openLegal('privacy')">
                    隐私政策</button
                  >及<button type="button" class="legal-link" @click="openLegal('disclaimer')">
                    免责声明
                  </button>
                </div>
              </div>
              <small v-if="showAgree && legal?.document_set_id"
                >协议版本 {{ legal.version }} · {{ legal.document_set_id.slice(0, 12) }}</small
              >
              <button v-else-if="showAgree && !legalBusy" type="button" @click="loadLegal">
                重试读取协议版本
              </button>
              <label v-if="mode === 'login' || mode === 'confirm'" class="remember-row">
                <input
                  id="auth-remember"
                  v-model="form.remember"
                  type="checkbox"
                  :disabled="loading"
                />
                <span>在此设备保持登录<small>30 天内免登录</small></span>
              </label>
              <p v-if="error" class="error" role="alert">{{ error }}</p>
              <p v-if="error && qqRegistrationOnly && mode !== 'confirm'" class="login-hint">
                原账号使用非 QQ
                邮箱或第三方登录？若无法登录，请先联系管理员核实迁移方式。注册新号不会转移原有资料和权益。
                <router-link to="/disclaimer?doc=privacy" target="_blank" rel="noopener"
                  >查看隐私政策与联系方式</router-link
                >
              </p>
              <p v-if="info" class="info" role="status">{{ info }}</p>
              <button class="primary-btn" type="submit" :disabled="loading">
                {{ loading ? '请稍候…' : submitLabel }}<ArrowUpRight v-if="!loading" :size="18" />
              </button>
              <button
                v-if="mode === 'confirm'"
                type="button"
                class="forgot-btn"
                :disabled="loading"
                @click="cancelRegistration"
              >
                <ArrowLeft :size="14" />取消注册，返回登录
              </button>
              <button
                v-if="mode === 'login' && passwordResetAvailable"
                type="button"
                class="forgot-btn"
                :disabled="loading"
                @click="switchMode('forgot')"
              >
                忘记密码？用邮箱验证码找回
              </button>
              <p v-else-if="mode === 'login'" class="login-hint">
                邮箱找回服务暂不可用，请联系管理员。
              </p>
              <p v-if="isCodeLogin && registrationOpen !== false" class="login-hint">
                {{ codeLoginHint }}
              </p>
              <div v-if="mode === 'forgot' || mode === 'phone'" class="bottom-links">
                <button
                  type="button"
                  class="text-button"
                  :disabled="loading"
                  @click="switchMode('login')"
                >
                  <ArrowLeft :size="14" />返回邮箱登录
                </button>
              </div>
            </form>

            <router-link :to="GUEST_TASK_PATH" class="btn btn-outline btn-block mt12"
              >体验本机任务</router-link
            >

            <p v-if="registrationOpen === false" class="admission-note">
              注册暂未开放，请等待开放注册。
            </p>
            <p v-else-if="configError" class="admission-note">
              暂时无法确认登录方式与注册状态。已有账号仍可用邮箱密码登录。<button
                type="button"
                class="text-button"
                @click="loadPublicConfig"
              >
                重试
              </button>
            </p>
            <p v-if="passwordOnly && !configLoading && !configError" class="admission-note">
              内测期间仅支持账号密码登录。
            </p>
            <div class="agree">
              <router-link to="/disclaimer?doc=terms" target="_blank" rel="noopener"
                >在新页查阅协议与版本</router-link
              >
            </div>
            <div v-if="passwordOnly" class="agree">
              <button type="button" class="legal-link" @click="openLegal('terms')">用户协议</button
              ><button type="button" class="legal-link" @click="openLegal('privacy')">
                隐私政策
              </button>
            </div>

            <div
              v-if="availableProviders.length && mode !== 'forgot' && mode !== 'confirm'"
              class="third-party"
            >
              <div class="tp-divider"><span>快捷登录通道</span></div>
              <div class="tp-buttons">
                <button
                  v-for="provider in availableProviders"
                  :key="provider.id"
                  type="button"
                  class="tp-btn"
                  :disabled="loading"
                  @click="thirdParty(provider.id)"
                >
                  <span class="tp-ic" :style="{ color: provider.color }"
                    ><Github v-if="provider.id === 'github'" :size="17" /><svg
                      v-else-if="provider.id === 'wechat'"
                      class="brand-svg"
                      viewBox="0 0 24 24"
                      aria-hidden="true"
                    >
                      <path :d="WECHAT_PATH" /></svg
                    ><svg
                      v-else-if="provider.id === 'qq'"
                      class="brand-svg"
                      viewBox="0 0 24 24"
                      aria-hidden="true"
                    >
                      <path :d="QQ_PATH" /></svg
                    ><Smartphone v-else :size="17" /></span
                  ><span>{{ provider.label }}</span>
                </button>
              </div>
            </div>
            <MoreLoginDialog
              v-if="mode === 'login'"
              :methods="loginMethods"
              :loading="loading"
              @choose="chooseLoginMethod"
            />
          </div>
        </section>
      </div>
    </div>

    <dialog
      ref="legalDialog"
      class="modal"
      aria-labelledby="auth-legal-heading"
      @click.self="dismissLegalBackdrop"
    >
      <div class="modal-head">
        <h2 id="auth-legal-heading">
          {{ legalTab === 'terms' ? '用户协议' : legalTab === 'privacy' ? '隐私政策' : '免责声明' }}
        </h2>
        <button type="button" autofocus @click="closeLegal">关闭</button>
      </div>
      <p v-if="legalBusy" class="modal-body" role="status">正在读取协议…</p>
      <small v-if="legal?.documents?.[legalTab]"
        >版本 {{ legal.version }} · SHA-256 {{ legal.documents[legalTab].sha256 }}</small
      >
      <pre v-if="legal" class="modal-body" tabindex="0">{{ legal[legalTab] }}</pre>
      <div v-else-if="!legalBusy" class="modal-body" role="status">
        暂时无法读取协议。<button type="button" class="text-button" @click="openLegal(legalTab)">
          重试
        </button>
      </div>
    </dialog>
  </div>
</template>

<style src="../../assets/styles/auth.css" scoped></style>
<style src="../../assets/styles/auth-redesign.css" scoped></style>
