<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { authApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { localAccountScope } from '../db'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const notices = {
  cancelled: '已取消本次绑定，可继续使用原登录方式。需要绑定时请重新验证密码。',
  session_changed: '授权期间登录会话已变化，本次未完成绑定。请核对当前账号后重新验证密码。',
  conflict: '此第三方身份无法绑定到当前账号。请继续使用原登录方式，或使用另一个第三方身份。',
  unavailable: '第三方绑定暂时不可用，可继续使用原登录方式，稍后重试。',
  failed: '本次绑定未完成。请刷新登录方式确认当前状态，再重新验证密码发起绑定。',
}
const bindingNotice = computed(() => typeof route.query?.binding_error === 'string'
  && Object.hasOwn(notices, route.query.binding_error) ? notices[route.query.binding_error] : '')
const data = ref(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const action = ref(null)
const password = ref('')
const bindingLabel = computed(() => ({ github: 'GitHub', google: 'Google', microsoft: 'Microsoft' })[action.value] || '')
let generation = 0
let alive = true
function guard(checkLocal = true) {
  const current = generation, owner = auth.user?.id, scope = localAccountScope()
  return () => {
    if (!alive || current !== generation || owner !== auth.user?.id) throw new Error('账号已变化，请重新操作')
    if (checkLocal) scope.assertCurrent()
  }
}
async function load() {
  if (!auth.user || loading.value || busy.value) return
  const check = guard(false)
  loading.value = true
  error.value = ''
  try { const result = await authApi.bindings(); check(); data.value = result }
  catch (e) { try { check(); error.value = e.message || '登录方式读取失败' } catch { /* Stale account. */ } }
  finally { try { check(); loading.value = false } catch { /* Stale account. */ } }
}
function choose(value) {
  if (busy.value) return
  action.value = value
  password.value = ''
  error.value = ''
}
async function submit() {
  if (busy.value || !action.value || !password.value) return
  const check = guard(), checkUi = guard(false), selected = action.value, proof = password.value, started = generation
  password.value = ''
  busy.value = true
  error.value = ''
  try {
    check()
    if (['github', 'google', 'microsoft'].includes(selected)) {
      const result = await (selected === 'microsoft' ? authApi.bindMicrosoft(proof) : selected === 'google' ? authApi.bindGoogle(proof) : authApi.bindGitHub(proof))
      check()
      const target = new URL(result.url)
      const allowed = selected === 'google' ? ['https://accounts.google.com', '/o/oauth2/v2/auth'] : ['https://github.com', '/login/oauth/authorize']
      const microsoft = target.origin === 'https://login.microsoftonline.com' && /^\/(common|organizations|consumers|[0-9a-f-]{36})\/oauth2\/v2\.0\/authorize$/.test(target.pathname)
      if (selected === 'microsoft' ? !microsoft : target.origin !== allowed[0] || target.pathname !== allowed[1]) throw new Error('授权地址无效，请重新发起')
      window.location.assign(target.href)
    } else {
      const result = await authApi.revokeBinding(selected.id, proof)
      check()
      if (!result.unbound || !result.reauthenticate) throw new Error('解绑结果未确认，请刷新登录方式')
      // Logout preserves this account's private IndexedDB and pending synchronization.
      const ended = await auth.finishSessionRevocation()
      if (ended && alive && !auth.user && generation === started + 1) await router.replace('/login')
      if (!ended) { checkUi(); error.value = '会话已变化，请刷新登录方式后重新操作' }
    }
  } catch (e) { try { checkUi(); error.value = e.message || '操作失败，请重试' } catch { /* Stale account. */ } }
  finally { try { checkUi(); busy.value = false } catch { /* Stale account. */ } }
}
watch(() => auth.user?.id, () => {
  generation += 1
  data.value = null; action.value = null; password.value = ''; error.value = ''; loading.value = false; busy.value = false
  load()
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => { alive = false; generation += 1; password.value = '' })
</script>

<template>
  <section class="card login-bindings" aria-labelledby="login-bindings-title">
    <div class="bindings-heading"><h2 id="login-bindings-title">登录方式</h2><button type="button" class="btn btn-outline btn-sm" :disabled="loading || busy" @click="load">刷新登录方式</button></div>
    <p>绑定后使用同一个研时账号，学习记录保持不变。第三方邮箱相同也不会自动合并账号。</p>
    <p v-if="bindingNotice" role="status">{{ bindingNotice }}</p>
    <p v-if="loading" role="status">正在读取登录方式…</p>
    <template v-if="data">
      <p v-if="!data.items.length">尚未绑定第三方登录方式。</p>
      <ul v-else><li v-for="item in data.items" :key="item.id"><span>{{ item.label }}{{ item.nickname ? ` · ${item.nickname}` : '' }}<small>{{ item.available ? '渠道可用' : '渠道暂未开放，绑定仍保留' }}</small></span><button v-if="['github','google','microsoft'].includes(item.provider) && !auth.isAdmin" type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="choose(item)">解绑 {{ item.label }}</button></li></ul>
      <button v-if="data.can_bind_github" type="button" class="btn btn-outline" :disabled="busy" @click="choose('github')">绑定 GitHub</button>
      <p v-else-if="!data.can_bind_google && !data.can_bind_microsoft">GitHub 绑定暂未开放。</p>
      <button v-if="data.can_bind_google" type="button" class="btn btn-outline" :disabled="busy" @click="choose('google')">绑定 Google</button>
      <button v-if="data.can_bind_microsoft" type="button" class="btn btn-outline" :disabled="busy" @click="choose('microsoft')">绑定 Microsoft</button>
    </template>
    <form v-if="action" @submit.prevent="submit">
      <h3>{{ typeof action === 'string' ? `验证原账号并绑定 ${bindingLabel}` : `确认解绑 ${action.label}` }}</h3>
      <p v-if="typeof action !== 'string'">将退出此账号的全部登录设备。请使用已验证的原账号邮箱和密码重新登录；学习记录和本机未同步数据会保留。</p>
      <p v-else>先验证当前密码，再前往 {{ bindingLabel }} 授权。若该身份已绑定其他研时账号，本次绑定会被拒绝。</p>
      <label>当前研时密码<input v-model="password" type="password" autocomplete="current-password" maxlength="72" required :disabled="busy" /></label>
      <div class="bindings-actions"><button class="btn btn-primary" type="submit" :disabled="busy || !password">{{ busy ? '正在处理…' : typeof action === 'string' ? `验证并前往 ${bindingLabel}` : '验证密码并解绑' }}</button><button class="btn btn-outline" type="button" :disabled="busy" @click="choose(null)">取消</button></div>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.login-bindings { padding: 20px; min-width: 0; }
.login-bindings button, input { min-height: 44px; }
.login-bindings > .btn { margin: 4px 8px 4px 0; }
.bindings-heading, li, .bindings-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
h2 { font-size: 17px; margin: 0; } h3 { font-size: 15px; }
p, small { font-size: 13px; line-height: 1.7; color: var(--text-secondary); overflow-wrap: anywhere; }
ul { list-style: none; padding: 0; } li { padding: 10px 0; } small { display: block; }
form { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--border); }
label { display: grid; gap: 8px; font-size: 14px; } input { width: 100%; min-width: 0; box-sizing: border-box; padding: 10px; border: 1px solid var(--border); border-radius: 8px; }
.bindings-actions { justify-content: flex-start; margin-top: 12px; } [role=alert] { color: #b42318; }
</style>
