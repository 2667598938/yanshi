<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { ownerRequest } from '../api/owner'
const props = defineProps({ token: { type: String, required: true } })
const emit = defineEmits(['sessions-ended', 'session-invalid'])
const action = ref(''), password = ref(''), nextPassword = ref(''), confirmPassword = ref(''), confirmAll = ref(false)
const busy = ref(false), error = ref('')
let alive = true
const controller = new AbortController()
function erase() { password.value = ''; nextPassword.value = ''; confirmPassword.value = ''; confirmAll.value = false }
function choose(value) { if (!busy.value) { erase(); error.value = ''; action.value = value } }
async function submit() {
  if (busy.value) return
  error.value = ''
  if (action.value === 'password' && nextPassword.value !== confirmPassword.value) { error.value = '两次新密码不一致'; return }
  if (action.value === 'all' && !confirmAll.value) { error.value = '请确认退出全部 Owner 会话，包含当前会话'; return }
  const selected = action.value
  const body = selected === 'password' ? { current_password: password.value, new_password: nextPassword.value } : { password: password.value, confirm_all: true }
  erase(); busy.value = true
  try {
    const result = await ownerRequest(selected === 'password' ? '/password' : '/sessions/revoke-all', { token: props.token, body, signal: controller.signal })
    if (!alive) return
    emit('sessions-ended', { ...result, message: selected === 'password' ? 'Owner 密码已修改，全部 Owner 会话已退出，请重新登录' : '全部 Owner 会话已退出，请重新登录' })
    action.value = ''
  } catch (e) {
    if (!alive) return
    error.value = e.message
    if (e.status === 401) emit('session-invalid')
  } finally { if (alive) busy.value = false }
}
onBeforeUnmount(() => { alive = false; erase(); controller.abort() })
</script>

<template>
  <section class="owner-credentials" aria-label="Owner 密码与全部会话">
    <h2>密码与登录安全</h2>
    <button class="btn btn-outline" type="button" :disabled="busy" @click="choose('password')">修改 Owner 密码</button>
    <button class="btn btn-outline" type="button" :disabled="busy" @click="choose('all')">退出全部 Owner 会话</button>
    <p>操作需要近期二次验证和当前密码，成功后全部 Owner 会话（包括当前会话）都会退出。普通学习账号不受影响。</p>
    <p>未提交的处理说明仅留在本页，同一 Owner 重新登录后恢复；离开本页会丢失。</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <form v-if="action" @submit.prevent="submit">
      <h3>{{ action === 'password' ? '确认修改 Owner 密码' : '确认退出全部 Owner 会话' }}</h3>
      <label for="owner-security-password">当前 Owner 密码</label>
      <input id="owner-security-password" v-model="password" type="password" required autocomplete="current-password" :disabled="busy" />
      <template v-if="action === 'password'">
        <label for="owner-security-new">新密码（12–72 字节）</label>
        <input id="owner-security-new" v-model="nextPassword" type="password" required autocomplete="new-password" :disabled="busy" />
        <label for="owner-security-confirm">再次输入新密码</label>
        <input id="owner-security-confirm" v-model="confirmPassword" type="password" required autocomplete="new-password" :disabled="busy" />
      </template>
      <label v-else class="confirm-all"><input v-model="confirmAll" type="checkbox" :disabled="busy" />我确认退出全部 Owner 会话，包含当前会话</label>
      <button class="btn btn-primary" :disabled="busy">{{ busy ? '正在处理…' : action === 'password' ? '确认修改并退出' : '确认全部退出' }}</button>
      <button class="btn btn-outline" type="button" :disabled="busy" @click="choose('')">取消</button>
    </form>
  </section>
</template>

<style scoped>
.owner-credentials{margin:24px 0;padding-block:16px;border-block:1px solid #ccc;overflow-wrap:anywhere}form{display:grid;gap:10px}input:not([type=checkbox]){min-width:0;max-width:100%;box-sizing:border-box;padding:12px;font:inherit;border:1px solid #bbb;border-radius:8px}.confirm-all{display:flex;align-items:flex-start;gap:8px}button{margin:8px 8px 8px 0}[role=alert]{color:#a12030}
</style>
