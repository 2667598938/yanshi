<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { ownerRequest } from '../api/owner'
const props = defineProps({ token: { type: String, required: true } })
const emit = defineEmits(['session-invalid'])
const open = ref(false), busy = ref(false), password = ref(''), code = ref(''), error = ref(''), message = ref('')
const controller = new AbortController()
let alive = true
function close() { if (!busy.value) { open.value = false; password.value = ''; code.value = ''; error.value = '' } }
async function submit() {
  if (busy.value) return
  busy.value = true; error.value = ''; message.value = ''
  const body = { password: password.value, code: code.value }
  password.value = ''; code.value = ''
  try {
    const result = await ownerRequest('/reauthenticate', { token: props.token, body, signal: controller.signal })
    if (!alive) return
    open.value = false
    message.value = '已重新验证。处理说明已保留，请核对后再次提交。回执：' + result.receipt_id
  } catch (e) {
    if (!alive) return
    error.value = e.message
    if (e.status === 401) emit('session-invalid')
  } finally { if (alive) busy.value = false }
}
onBeforeUnmount(() => { alive = false; password.value = ''; code.value = ''; controller.abort() })
</script>

<template>
  <section class="owner-reauthentication" aria-label="Owner 近期二次验证">
    <button v-if="!open" class="btn btn-outline" type="button" @click="open = true; message = ''">重新验证以继续操作</button>
    <p v-if="message" role="status">{{ message }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <form v-if="open" @submit.prevent="submit">
      <h2>重新验证 Owner 身份</h2>
      <p>待办和处理说明保留。验证成功后，请自行确认并再次提交操作。</p>
      <label for="owner-reauth-password">Owner 密码</label>
      <input id="owner-reauth-password" v-model="password" type="password" autocomplete="current-password" required :disabled="busy" />
      <label for="owner-reauth-code">验证器中的新验证码</label>
      <input id="owner-reauth-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required :disabled="busy" />
      <button class="btn btn-primary" :disabled="busy">{{ busy ? '正在验证…' : '确认重新验证' }}</button>
      <button class="btn btn-outline" type="button" :disabled="busy" @click="close">取消验证</button>
    </form>
  </section>
</template>

<style scoped>
.owner-reauthentication{margin:20px 0;overflow-wrap:anywhere}form{display:grid;gap:10px;padding:16px 0}input{min-width:0;max-width:100%;box-sizing:border-box;font:inherit;padding:12px;border:1px solid #bbb;border-radius:8px}[role=alert]{color:#a12030}[role=status]{color:#256044}
</style>
