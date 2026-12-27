<script setup>
import { onBeforeUnmount, reactive, ref } from 'vue'
import { adminApi } from './api'

const props = defineProps({ member: { type: Object, required: true } })
defineEmits(['close'])
const proof = reactive({ subject: '', password: '', otp: '' })
const reason = ref('user_request')
const busy = ref(false)
const ticket = ref(null)
const error = ref('')
const labels = {
  queued: '等待发送',
  sent: '已发送，等待本人完成',
  failed: '发送失败，未完成恢复',
  revoked: '已撤销',
  completed: '本人已完成恢复',
  expired: '已过期',
}
let key = crypto.randomUUID()
const token = ref('')
let closed = false

function prepareNext() {
  key = crypto.randomUUID()
  ticket.value = null
}

function release() {
  if (token.value) adminApi.recoveryLogout(token.value).catch(() => {})
  token.value = ''
}

onBeforeUnmount(() => {
  closed = true
  release()
})

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (!token.value) {
      const result = await adminApi.recoveryLogin({ ...proof })
      token.value = result.token
      proof.password = proof.otp = ''
      if (closed) return release()
    }
    if (action === 'latest') {
      const data = await adminApi.recoveryLatest(props.member.id, token.value)
      if (data.status === 'none') error.value = '此账号没有由你创建的恢复工单'
      else ticket.value = data
    } else if (action === 'create') {
      ticket.value = await adminApi.recoveryCreate(
        { user_id: props.member.id, reason: reason.value, key },
        token.value,
      )
    } else {
      const request = action === 'revoke' ? adminApi.recoveryRevoke : adminApi.recoveryStatus
      ticket.value = await request(ticket.value.id, token.value)
    }
  } catch (e) {
    error.value = e.message
    if (e.status === 403) release()
  } finally {
    proof.password = proof.otp = ''
    busy.value = false
  }
}
</script>

<template>
  <div class="sheet-title">协助恢复 · {{ member.nickname }}（账号 {{ member.id }}）</div>
  <p>仅向本人已验证的邮箱发送一次性凭证。本人完成重置后，旧会话将失效。</p>
  <form @submit.prevent="run(ticket ? 'status' : 'create')">
    <label v-if="!ticket" class="sf">
      <span>申请原因</span>
      <select v-model="reason" :disabled="busy">
        <option value="user_request">本人申请</option>
        <option value="suspected_compromise">疑似账号被盗</option>
      </select>
    </label>
    <template v-if="!token">
      <label class="sf"
        ><span>独立恢复账号</span><input v-model="proof.subject" required autocomplete="off"
      /></label>
      <label class="sf"
        ><span>操作员密码</span
        ><input v-model="proof.password" type="password" required autocomplete="off"
      /></label>
      <label class="sf"
        ><span>动态口令</span
        ><input
          v-model="proof.otp"
          required
          inputmode="numeric"
          pattern="[0-9]{6}"
          autocomplete="one-time-code"
      /></label>
    </template>
    <div v-if="ticket" role="status" class="receipt">
      <strong>{{ labels[ticket.status] }}</strong>
      <div>工单 {{ ticket.id }}</div>
      <div>有效期至 {{ new Date(ticket.expires_at).toLocaleString('zh-CN') }}</div>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="btn btn-primary btn-block mt16" :disabled="busy" type="submit">
      {{ ticket ? '刷新工单' : '验证并发送恢复凭证' }}
    </button>
    <button
      v-if="!ticket"
      type="button"
      class="btn btn-ghost btn-block mt8"
      :disabled="busy"
      @click="run('latest')"
    >
      查找最近工单
    </button>
    <button
      v-if="['failed', 'expired', 'revoked'].includes(ticket?.status)"
      type="button"
      class="btn btn-ghost btn-block mt8"
      :disabled="busy"
      @click="prepareNext"
    >
      准备新申请
    </button>
    <button
      v-if="token && ['sent', 'queued'].includes(ticket?.status)"
      class="btn btn-ghost btn-block mt8"
      :disabled="busy"
      type="button"
      @click="run('revoke')"
    >
      撤销工单
    </button>
    <button class="btn btn-ghost btn-block mt8" type="button" @click="$emit('close')">关闭</button>
  </form>
</template>

<style scoped>
.sf {
  display: grid;
  gap: 5px;
  margin-top: 12px;
  font-size: 14px;
}
.sf input,
.sf select {
  height: 44px;
  width: 100%;
  color: inherit;
  background: var(--card, white);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0 12px;
}
.sheet-title {
  font-size: 18px;
  font-weight: 700;
  margin-bottom: 8px;
}
[role='alert'] {
  margin-top: 10px;
  color: var(--danger, #a72d35);
}
.receipt {
  overflow-wrap: anywhere;
  margin-top: 1rem;
}
p,
.receipt {
  line-height: 1.65;
  font-size: 14px;
}
</style>
