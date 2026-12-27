<script setup>
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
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
const channel = ref('')
const guidance = {
  verified_email: '已核实本人邮箱。请确认账号和申请原因后再发送。',
  needs_review: '缺少可靠的邮箱绑定，请转人工核验身份。此处无法发送凭证或代设密码。',
  original_provider: '请由本人通过原登录方式找回账号。此处无法重置密码。',
  unavailable: '当前账号不可申请恢复，请核对账号状态。',
}
let generation = 0

function prepareNext() {
  key = crypto.randomUUID()
  ticket.value = null
  channel.value = ''
}

function release() {
  if (token.value) adminApi.recoveryLogout(token.value).catch(() => {})
  token.value = ''
  channel.value = ''
}

function clearAccount() {
  generation++
  release()
  prepareNext()
  proof.subject = proof.password = proof.otp = ''
  reason.value = 'user_request'
  error.value = ''
  busy.value = false
}

watch(() => props.member.id, clearAccount, { flush: 'sync' })
onBeforeUnmount(clearAccount)

async function run(action) {
  if (busy.value) return
  const uid = props.member.id
  const current = generation
  busy.value = true
  error.value = ''
  try {
    if (!token.value) {
      const result = await adminApi.recoveryLogin({ ...proof })
      if (generation !== current) {
        adminApi.recoveryLogout(result.token).catch(() => {})
        return
      }
      token.value = result.token
      proof.password = proof.otp = ''
    }
    if (action === 'check') {
      const data = await adminApi.recoveryEligibility(uid, token.value)
      if (generation === current) channel.value = data.channel || 'unavailable'
      return
    }
    let data
    if (action === 'latest') {
      data = await adminApi.recoveryLatest(uid, token.value)
    } else if (action === 'create') {
      if (channel.value !== 'verified_email') return
      data = await adminApi.recoveryCreate({ user_id: uid, reason: reason.value, key }, token.value)
    } else {
      const request = action === 'revoke' ? adminApi.recoveryRevoke : adminApi.recoveryStatus
      data = await request(ticket.value.id, token.value)
    }
    if (generation !== current) return
    if (data.status === 'none') error.value = '此账号没有由你创建的恢复工单'
    else ticket.value = data
  } catch (e) {
    if (generation !== current) return
    error.value = e.message
    if (e.status === 403) release()
  } finally {
    if (generation === current) {
      proof.password = proof.otp = ''
      busy.value = false
    }
  }
}
</script>

<template>
  <div class="sheet-title">协助恢复 · {{ member.nickname }}（账号 {{ member.id }}）</div>
  <p>仅向本人已验证的邮箱发送一次性凭证。本人完成重置后，旧会话将失效。</p>
  <form
    @submit.prevent="run(ticket ? 'status' : channel === 'verified_email' ? 'create' : 'check')"
  >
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
    <p v-if="channel && !ticket" role="status">{{ guidance[channel] || guidance.unavailable }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="btn btn-primary btn-block mt16" :disabled="busy" type="submit">
      {{ ticket ? '刷新工单' : channel === 'verified_email' ? '确认发送恢复凭证' : '核对恢复方式' }}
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
