<script setup>
import { onMounted, onBeforeUnmount, reactive, ref } from 'vue'
import { http } from '../../platform/http/client'
import { useAuthStore } from '../../features/account/stores/auth'

const emit = defineEmits(['ready'])
const auth = useAuthStore()
const path = '/owner/workspace-session'
const form = reactive({ subject: '', password: '', otp: '' })
const unlocked = ref(false)
const summary = ref(null)
const busy = ref(true)
const error = ref('')
let timer
let alive = true
let generation = 0

function lock() {
  ++generation
  clearTimeout(timer)
  summary.value = null
  unlocked.value = false
  emit('ready', false)
}
async function open(initial = false) {
  if (busy.value && !initial) return
  const current = ++generation
  busy.value = true
  error.value = ''
  try {
    const result = initial ? await http.get(path) : await http.post(path, { ...form })
    if (!alive || current !== generation) return
    const stats = result.access === 'overview' ? await http.get('/admin/overview') : null
    if (!alive || current !== generation) return
    if (result.access === 'overview' && !stats) throw new Error('无法读取后台概览')
    const remaining = result.expires_at * 1000 - Date.now()
    if (!Number.isFinite(remaining) || remaining <= 0) throw new Error('会话已过期，请重新验证')
    unlocked.value = true
    summary.value = stats
    emit('ready', !stats)
    timer = setTimeout(lock, remaining)
  } catch (e) {
    if (!initial || e.status !== 403) error.value = e.message
  } finally {
    form.password = form.otp = ''
    busy.value = false
  }
}

async function close() {
  lock()
  busy.value = true
  try {
    await http.del(path)
  } catch (e) {
    if (e.status !== 403) error.value = '本页已锁定，服务端退出未确认，请退出账号。'
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  window.addEventListener('yanshi:workspace-expired', lock)
  open(true)
})
onBeforeUnmount(() => {
  alive = false
  window.removeEventListener('yanshi:workspace-expired', lock)
  lock()
})
</script>
<template>
  <template v-if="unlocked">
    <div class="workspace-session">
      <button type="button" class="btn btn-ghost" @click="close">锁定后台</button>
    </div>
    <section v-if="summary" class="workspace-gate" aria-label="后台只读概览">
      <h1>后台概览</h1>
      <p>当前身份仅可查看汇总数据。</p>
      <p>学员 {{ summary.member_count }} 人 · 会员 {{ summary.vip_count }} 人</p>
      <p>今日新增 {{ summary.new_today }} 人 · 待处理工单 {{ summary.support_open }} 件</p>
      <button type="button" class="btn btn-ghost" @click="auth.logout()">退出账号</button>
    </section>
    <slot v-else />
  </template>
  <section v-else class="workspace-gate" aria-labelledby="workspace-heading">
    <h1 id="workspace-heading">验证后台身份</h1>
    <p>请使用独立后台账号及动态口令。验证成功后，本次登录可访问后台 15 分钟。</p>
    <form @submit.prevent="open(false)">
      <label
        >后台账号<input
          :disabled="busy"
          v-model="form.subject"
          autocomplete="username"
          required
          maxlength="64"
      /></label>
      <label
        >后台密码<input
          :disabled="busy"
          v-model="form.password"
          type="password"
          autocomplete="current-password"
          required
          maxlength="72"
      /></label>
      <label
        >后台动态口令<input
          :disabled="busy"
          v-model="form.otp"
          inputmode="numeric"
          autocomplete="one-time-code"
          pattern="[0-9]{6}"
          required
      /></label>
      <p v-if="error" role="alert">{{ error }}</p>
      <button type="submit" class="btn btn-primary" :disabled="busy">
        {{ busy ? '正在验证…' : '验证并进入后台' }}
      </button>
      <button type="button" class="btn btn-ghost" @click="auth.logout()">退出账号</button>
    </form>
  </section>
</template>
<style scoped>
.workspace-session {
  display: flex;
  justify-content: flex-end;
  margin: 0 0 8px;
}
.workspace-gate {
  max-width: 420px;
  margin: 6vh auto;
  padding: 24px;
  background: var(--card, white);
  border: 1px solid var(--line);
  border-radius: 18px;
}
.workspace-gate h1 {
  font-size: 1.35rem;
}
.workspace-gate p {
  line-height: 1.6;
  font-size: 0.94rem;
}
.workspace-gate form,
.workspace-gate label {
  display: grid;
  gap: 10px;
  min-width: 0;
}
.workspace-gate input {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  padding: 10px;
  color: inherit;
  font: inherit;
  border: 1px solid var(--line);
  background: transparent;
  border-radius: 9px;
}
.workspace-gate [role='alert'] {
  color: var(--danger, #ad342f);
}
</style>
