<script setup>
import { computed, ref } from 'vue'
import { createIdentityClient } from '../src/api/identity.js'

let client = createIdentityClient()
const email = ref('')
const password = ref('')
const currentSessionId = ref(null)
const sessions = ref(null)
const pendingRevocation = ref(null)
const refreshNeedsLogin = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const currentSession = computed(() =>
  sessions.value?.find((session) => session.id === currentSessionId.value && session.status === 'active'),
)

const sessionStatuses = { active: '有效', expired: '已过期', revoked: '已撤销' }
const dateTime = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
const displayTime = (value) => dateTime.format(new Date(value))

function clearLocalSession() {
  client = createIdentityClient()
  currentSessionId.value = null
  sessions.value = null
  pendingRevocation.value = null
}

async function loadSessions() {
  try {
    sessions.value = (await client.listSessions()).items
  } catch (failure) {
    sessions.value = null
    if (failure.status === 401) {
      clearLocalSession()
      error.value = '会话已失效，请重新登录。'
    } else {
      error.value = '暂时无法读取设备会话，请重试。'
    }
  }
}

async function logIn() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const request = client.login(email.value.trim(), password.value)
    password.value = ''
    const session = await request
    currentSessionId.value = session.id
    refreshNeedsLogin.value = false
    email.value = ''
    await loadSessions()
  } catch (failure) {
    if (failure.code === 'SESSION_LOCK_UNAVAILABLE') {
      error.value = '当前浏览器无法协调登录，请使用支持 Web Locks 的浏览器。'
    } else if (failure.status === 429) {
      error.value = '登录请求过多，请稍后重试。'
    } else if (failure.status === 401) {
      error.value = '邮箱或密码不正确。'
    } else {
      error.value = '暂时无法完成登录，请稍后重试。'
    }
  } finally {
    password.value = ''
    busy.value = false
  }
}

async function refreshList() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await loadSessions()
  } finally {
    busy.value = false
  }
}

async function refreshSession() {
  if (busy.value || pendingRevocation.value || refreshNeedsLogin.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const session = await client.refresh()
    if (typeof session.id !== 'string' || !session.id) throw new Error('Unconfirmed session refresh')
    currentSessionId.value = session.id
    email.value = ''
    password.value = ''
    await loadSessions()
    if (!currentSessionId.value) refreshNeedsLogin.value = true
    else if (!error.value) notice.value = '会话已刷新。'
  } catch (failure) {
    clearLocalSession()
    password.value = ''
    refreshNeedsLogin.value = true
    if (failure.status === 401) {
      error.value = '会话无法恢复，请重新登录。'
    } else if (failure.code === 'SESSION_LOCK_UNAVAILABLE') {
      error.value = '当前浏览器无法协调会话刷新，请使用支持 Web Locks 的浏览器登录。'
    } else {
      error.value = '未收到会话刷新确认，请重新登录。'
    }
  } finally {
    busy.value = false
  }
}

async function logOut() {
  const session = currentSession.value
  if (busy.value || !session) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const result = await client.revokeSession(session.id, session.revision, crypto.randomUUID())
    if (result.data?.revoked !== true) throw new Error('Unconfirmed session revocation')
    clearLocalSession()
    notice.value = '当前会话已退出。'
  } catch (failure) {
    if (failure.code === 'REVISION_CONFLICT') {
      await loadSessions()
      if (!error.value) error.value = '会话状态已更新，请重新退出。'
    } else {
      clearLocalSession()
      error.value = '已清除本地会话，但未收到服务端退出确认。'
    }
  } finally {
    busy.value = false
  }
}

function selectOtherSession(session) {
  pendingRevocation.value = session
  error.value = ''
  notice.value = ''
}

async function revokeOtherSession() {
  const session = pendingRevocation.value
  if (busy.value || !session) return
  pendingRevocation.value = null
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const result = await client.revokeSession(session.id, session.revision, crypto.randomUUID())
    if (result.data?.revoked !== true) throw new Error('Unconfirmed session revocation')
    await loadSessions()
    if (currentSessionId.value) notice.value = '所选设备的会话已撤销。'
  } catch (failure) {
    await loadSessions()
    if (currentSessionId.value) {
      const message = failure.code === 'REVISION_CONFLICT'
        ? '所选会话状态已更新，请核对后重新确认。'
        : '未收到另一设备的撤销确认，请核对会话列表。'
      error.value = error.value ? message + ' ' + error.value : message
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="screen">
    <section class="panel" aria-labelledby="heading">
      <p class="wordmark">研时</p>
      <h1 id="heading">{{ currentSessionId ? '设备会话' : '邮箱登录' }}</h1>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <form v-if="!currentSessionId" @submit.prevent="logIn">
        <fieldset :disabled="busy">
          <label for="email">邮箱</label>
          <input id="email" v-model="email" type="email" autocomplete="username" required>
          <label for="password">密码</label>
          <input id="password" v-model="password" type="password" autocomplete="current-password" required>
          <button class="primary" type="submit">{{ busy ? '正在登录…' : '登录' }}</button>
          <button v-if="!refreshNeedsLogin" class="secondary" type="button" @click="refreshSession">
            恢复会话
          </button>
        </fieldset>
      </form>
      <template v-else>
        <ul v-if="sessions?.length" aria-label="设备会话列表">
          <li v-for="session in sessions" :key="session.id">
            <div class="session-title">
              <strong>{{ session.id === currentSessionId ? '当前会话' : '其他会话' }}</strong>
              <span>{{ sessionStatuses[session.status] }}</span>
            </div>
            <dl>
              <dt>登录</dt>
              <dd><time :datetime="session.authenticated_at">{{ displayTime(session.authenticated_at) }}</time></dd>
              <dt>到期</dt>
              <dd><time :datetime="session.expires_at">{{ displayTime(session.expires_at) }}</time></dd>
            </dl>
            <template v-if="session.id !== currentSessionId && session.status === 'active'">
              <div v-if="pendingRevocation?.id === session.id" role="group" aria-label="确认撤销另一设备">
                <p>撤销后，所选设备需要重新登录。</p>
                <div class="actions">
                  <button class="secondary" type="button" @click="pendingRevocation = null">取消撤销</button>
                  <button class="secondary" type="button" @click="revokeOtherSession">确认撤销</button>
                </div>
              </div>
              <button v-else class="secondary" type="button" :disabled="busy || !!pendingRevocation"
                @click="selectOtherSession(session)">
                撤销此设备
              </button>
            </template>
          </li>
        </ul>
        <p v-if="sessions?.length === 0" role="status">没有可显示的会话。</p>
        <p v-if="busy" role="status">正在处理会话请求…</p>
        <div class="actions">
          <button class="secondary" type="button" :disabled="busy || !!pendingRevocation" @click="refreshList">
            刷新列表
          </button>
          <button class="secondary" type="button" :disabled="busy || !!pendingRevocation" @click="refreshSession">
            刷新当前会话
          </button>
          <button class="secondary" type="button" :disabled="busy || !!pendingRevocation || !currentSession" @click="logOut">
            退出当前会话
          </button>
        </div>
      </template>
    </section>
  </main>
</template>

<style>
:root { font-family: "Noto Sans SC", system-ui, sans-serif; color: #172b38; background: #edf2f5; }
body { margin: 0; }
.screen { min-height: 100vh; box-sizing: border-box; display: grid; place-items: center; padding: 24px; }
.panel { width: min(100%, 28rem); box-sizing: border-box; background: #fff; border: 1px solid #cfdbe3; border-radius: 20px; padding: clamp(22px, 5vw, 42px); box-shadow: 0 18px 50px #19394f18; }
.wordmark { margin: 0 0 18px; font-weight: 750; color: #245d7a; }
h1 { margin: 0 0 22px; font-size: clamp(1.75rem, 5vw, 2.2rem); }
fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
label { font-weight: 650; }
input { width: 100%; box-sizing: border-box; display: block; margin: 8px 0 16px; padding: 11px 12px; color: inherit; font: inherit; border: 1px solid #849fac; border-radius: 8px; }
button { min-height: 44px; padding: 8px 14px; font: inherit; cursor: pointer; border-radius: 8px; }
button:disabled { opacity: .6; cursor: default; }
.primary { width: 100%; color: #fff; background: #1d5573; border: 1px solid #1d5573; font-weight: 700; }
.actions { display: flex; flex-wrap: wrap; gap: 0 10px; }
.secondary { margin-top: 14px; color: #174962; background: #fff; border: 1px solid #849fac; }
ul { list-style: none; padding: 0; margin: 0; border-top: 1px solid #d6e1e8; }
li { padding: 12px 0; border-bottom: 1px solid #d6e1e8; }
.session-title { display: flex; justify-content: space-between; gap: 12px; }
.session-title span { color: #3b5766; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; margin: 8px 0 0; color: #3b5766; font-size: .9rem; }
dd { margin: 0; }
.error { color: #94272d; line-height: 1.5; }
:focus-visible { outline: 3px solid #2b6e8e; outline-offset: 2px; }
</style>
