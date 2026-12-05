<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ownerOperations } from '../api/owner'
const props = defineProps({ token: { type: String, required: true } })
const emit = defineEmits(['queued', 'session-invalid'])
const status = ref('failed'), data = ref(null), error = ref(''), message = ref(''), loading = ref(false), busy = ref(false), selected = ref(null), confirmed = ref(false)
const controller = new AbortController()
let alive = true
const labels = { failed: '发送失败', retry: '等待自动重试', pending: '等待发送', sending: '正在发送', sent: '发送程序已提交', cancelled: '已取消', all: '全部状态' }
const categories = { system: '系统通知', apply: '申请通知', vip: '会员通知', content: '内容通知' }
async function load(more = false) {
  if (loading.value || busy.value) return
  loading.value = true; error.value = ''
  const filter = status.value, cursor = more ? data.value?.next_before_id : null
  try {
    const result = await ownerOperations('/email-jobs?' + new URLSearchParams({ status: filter, ...(cursor ? { before_id: cursor } : {}) }), { token: props.token, signal: controller.signal })
    if (!alive) return
    data.value = { ...result, items: more ? [...(data.value?.items || []), ...result.items] : result.items }
    selected.value = null; confirmed.value = false
  } catch (e) { if (alive) { error.value = e.message; if (e.status === 401) emit('session-invalid') } }
  finally { if (alive) loading.value = false }
}
async function changeFilter() { data.value = null; selected.value = null; confirmed.value = false; await load() }
function choose(item) { selected.value = item; confirmed.value = false; error.value = ''; message.value = '' }
async function retry() {
  if (busy.value || !selected.value) return
  if (!confirmed.value) { error.value = '请确认可能重新发送通知邮件'; return }
  busy.value = true; error.value = ''; message.value = ''
  const item = selected.value
  try {
    const result = await ownerOperations('/email-jobs/' + item.id + '/retry', { token: props.token, body: { expected_revision: item.revision, confirm_send: true }, signal: controller.signal })
    if (!alive) return
    message.value = '邮件任务 #' + item.id + ' 已重新排队，尚不能确认收件人收到。回执：' + result.receipt_id
    selected.value = null; confirmed.value = false
    emit('queued')
  } catch (e) { if (alive) { error.value = e.message; if (e.status === 401) emit('session-invalid') } }
  finally { if (alive) busy.value = false }
  if (alive && !error.value) await load()
}
onMounted(() => load())
onBeforeUnmount(() => { alive = false; controller.abort() })
</script>

<template>
  <section id="owner-email-queue" class="owner-email-queue" aria-label="Owner 通知邮件异常处理">
    <h2>通知邮件异常</h2>
    <p>重试只会将原通知送往原收件地址，不创建新通知，不修改收件地址。重新排队不等于收件人已经收到。</p>
    <label for="owner-email-status">任务状态</label>
    <select id="owner-email-status" v-model="status" :disabled="loading || busy" @change="changeFilter"><option v-for="(label,key) in labels" :key="key" :value="key">{{ label }}</option></select>
    <button class="btn btn-outline" :disabled="loading || busy" @click="load()">刷新邮件队列</button>
    <p v-if="loading" role="status">正在读取邮件任务…</p>
    <p v-if="error" role="alert">{{ error }}</p><p v-if="message" role="status">{{ message }}</p>
    <p v-if="data?.delivery_mode === 'local_test'">当前为本地测试模式，不发送真实邮件。</p>
    <p v-else-if="data?.delivery_mode === 'unconfigured'">邮件服务未配置，请先通过服务端配置处理。</p>
    <p v-if="!data && !loading">邮件任务尚未读取成功。</p>
    <p v-else-if="data && !data.items.length">该状态暂无邮件任务。</p>
    <article v-for="item in data?.items || []" :key="item.id">
      <h3>任务 #{{ item.id }} · {{ categories[item.category] || '系统通知' }}</h3>
      <p>用户 #{{ item.user_id }} · {{ item.recipient_hint }}</p>
      <p>{{ labels[item.status] || '未知状态' }} · 本轮已尝试 {{ item.attempts }} 次</p>
      <p v-if="['failed','retry'].includes(item.status)">{{ item.error.message }}</p>
      <p v-if="item.retry_blocked_reason">不能重试：{{ item.retry_blocked_reason }}</p>
      <button v-if="item.can_retry" class="btn btn-outline" :disabled="busy || loading" @click="choose(item)">处理任务 #{{ item.id }}</button>
    </article>
    <button v-if="data?.next_before_id" class="btn btn-outline" :disabled="loading || busy" @click="load(true)">读取更多邮件任务</button>
    <form v-if="selected" @submit.prevent="retry">
      <h3>确认重试任务 #{{ selected.id }}</h3>
      <p>向 {{ selected.recipient_hint }} 重新排队原通知；已被领取或状态变化时会拒绝，请刷新确认。</p>
      <label><input v-model="confirmed" type="checkbox" :disabled="busy" />我确认可能重新发送这条通知邮件</label>
      <button class="btn btn-primary" :disabled="busy">确认重新排队</button>
      <button type="button" class="btn btn-outline" :disabled="busy" @click="selected = null; confirmed = false">取消处理</button>
    </form>
  </section>
</template>

<style scoped>
.owner-email-queue{border-block:1px solid #ccc;margin:24px 0;padding:20px 0;overflow-wrap:anywhere}article{padding:14px 0;border-bottom:1px solid #ddd}select{max-width:100%;padding:10px;font:inherit}button{margin:8px 8px 8px 0}form{display:grid;gap:10px;padding:16px 0}[role=alert]{color:#a12030}[role=status]{color:#256044}
</style>
