<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { authApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { localAccountScope } from '../db'

const auth = useAuthStore(), router = useRouter()
const data = ref(null), page = ref(1), loading = ref(false), busy = ref(false)
const selected = ref(null), password = ref(''), error = ref(''), receipt = ref('')
let generation = 0, alive = true
function guard(local = false) {
  const version = generation, owner = auth.user?.id, scope = localAccountScope()
  return () => {
    if (!alive || generation !== version || owner !== auth.user?.id) throw new Error('账号已变化，请重新操作')
    if (local) scope.assertCurrent()
  }
}
function time(value) {
  const date = new Date(value)
  return value && Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) : '未知'
}
async function load(target = page.value) {
  if (!auth.user || loading.value || busy.value) return
  const check = guard()
  loading.value = true; error.value = ''; data.value = null
  try { const result = await authApi.sessions(target); check(); data.value = result; page.value = target }
  catch (e) { try { check(); error.value = e.message || '登录会话读取失败' } catch { /* Stale account. */ } }
  finally { try { check(); loading.value = false } catch { /* Stale account. */ } }
}
function choose(row) {
  if (busy.value || loading.value) return
  selected.value = row; password.value = ''; error.value = ''; receipt.value = ''
}
async function submit() {
  if (busy.value || !selected.value || !password.value) return
  const row = selected.value, proof = password.value, check = guard(true), checkUi = guard(), started = generation
  password.value = ''; busy.value = true; error.value = ''; receipt.value = ''
  let reload = false
  try {
    check()
    const result = await authApi.revokeSession(row.id, proof)
    check()
    if (!result.revoked || result.session_id !== row.id) throw new Error('退出结果未确认，请刷新登录会话')
    if (result.current) {
      const ended = await auth.finishSessionRevocation()
      if (ended && alive && !auth.user && generation === started + 1) await router.replace('/login')
      if (!ended) { checkUi(); error.value = '当前会话已变化，请刷新后重新操作' }
    } else {
      selected.value = null
      receipt.value = `已退出 ${result.label}，处理时间 ${time(result.revoked_at)}（北京时间）。`
      reload = true
    }
  } catch (e) { try { checkUi(); error.value = e.message || '退出会话失败，请重试' } catch { /* Stale account. */ } }
  finally { try { checkUi(); busy.value = false } catch { /* Stale account. */ } }
  if (reload) { checkUi(); await load(page.value > 1 && data.value?.items.length === 1 ? page.value - 1 : page.value) }
}
watch(() => auth.user?.id, () => {
  generation += 1; data.value = null; selected.value = null; password.value = ''; error.value = ''; receipt.value = ''
  loading.value = false; busy.value = false; page.value = 1
  load()
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => { alive = false; generation += 1; password.value = '' })
</script>

<template>
  <section class="card login-sessions" aria-labelledby="login-sessions-title">
    <div class="session-heading"><h2 id="login-sessions-title">登录设备与会话</h2><button type="button" class="btn btn-outline btn-sm" :disabled="loading || busy" @click="load()">刷新登录会话</button></div>
    <p>按每次登录登记，浏览器信息仅供识别。时间均为北京时间，“最近续期”不代表当前在线。</p>
    <p v-if="loading" role="status">正在读取登录会话…</p>
    <template v-if="data">
      <p>已登记且仍有效的会话：{{ data.total }} 个</p>
      <p v-if="data.legacy_sessions_may_be_unlisted">旧版未登记的登录会在正常续期后出现，此列表可能尚未包含全部旧会话。</p>
      <ul><li v-for="row in data.items" :key="row.id"><div><strong>{{ row.label }}</strong><span v-if="row.current" class="current">当前会话</span><small>登录于 {{ time(row.created_at) }}<br />最近续期 {{ time(row.refreshed_at) }}</small></div><button type="button" class="btn btn-outline btn-sm" :disabled="busy || loading" :aria-label="`退出${row.current ? '当前' : ''}会话 ${row.label}`" @click="choose(row)">退出此会话</button></li></ul>
      <div v-if="page > 1 || data.has_more" class="session-actions"><button class="btn btn-outline" type="button" :disabled="page === 1 || loading || busy" @click="load(page - 1)">上一页</button><span>第 {{ page }} 页</span><button class="btn btn-outline" type="button" :disabled="!data.has_more || loading || busy" @click="load(page + 1)">下一页</button></div>
    </template>
    <form v-if="selected" @submit.prevent="submit"><h3>退出 {{ selected.label }}</h3><p>{{ selected.current ? '将退出当前登录。' : '将使这次登录的访问和续期凭据失效。' }}学习记录和本机未同步数据会保留。</p><label>当前研时密码<input v-model="password" type="password" autocomplete="current-password" required maxlength="72" :disabled="busy" /></label><div class="session-actions"><button class="btn btn-primary" type="submit" :disabled="busy || !password">{{ busy ? '正在处理…' : '验证密码并退出会话' }}</button><button class="btn btn-outline" type="button" :disabled="busy" @click="choose(null)">取消</button></div></form>
    <p v-if="receipt" role="status">{{ receipt }}</p><p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.login-sessions { min-width: 0; padding: 20px; }.session-heading, li, .session-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
h2 { font-size: 17px; margin: 0; } h3 { font-size: 15px; } p, small { font-size: 13px; line-height: 1.7; color: var(--text-secondary); overflow-wrap: anywhere; }
ul { list-style: none; margin: 0; padding: 0; } li { padding: 12px 0; border-bottom: 1px solid var(--border); } li div { min-width: 0; } small { display: block; }
.current { display: inline-block; margin-left: 8px; font-size: 12px; }.session-actions { justify-content: flex-start; margin-top: 12px; }
form { margin-top: 16px; } label { display: grid; gap: 8px; font-size: 14px; } input { width: 100%; min-width: 0; box-sizing: border-box; padding: 10px; border: 1px solid var(--border); border-radius: 8px; }
button, input { min-height: 44px; } [role=alert] { color: #b42318; }
</style>
