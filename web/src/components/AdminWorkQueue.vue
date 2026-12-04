<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { adminApi } from '../api'
import { fmtDateTime } from '../utils/time'

const emit = defineEmits(['open'])
const router = useRouter(), data = ref(null), loading = ref(false), error = ref('')
let generation = 0, alive = true
const total = computed(() => data.value?.queues.reduce((sum, row) => sum + row.count, 0) ?? 0)
const actions = { requests: '处理功能申请', inspirations: '审核励志投稿', resources: '进入资料审核', failed_emails: '查看失败邮件' }
async function refresh() {
  const request = ++generation
  loading.value = true; error.value = ''
  try {
    const next = await adminApi.workQueue()
    if (alive && request === generation) data.value = next
  } catch (failure) {
    if (alive && request === generation) { data.value = null; error.value = failure.message || '请稍后重试' }
  } finally { if (alive && request === generation) loading.value = false }
}
function open(key) {
  if (key === 'requests' || key === 'inspirations') emit('open', key)
  else if (key === 'resources') router.push('/admin/resources')
  else if (key === 'failed_emails') router.push('/admin/email-jobs?status=failed')
}
onMounted(refresh)
onBeforeUnmount(() => { alive = false; generation++ })
defineExpose({ refresh })
</script>

<template>
  <section class="work-queue card" aria-label="待办与异常" :aria-busy="loading">
    <header><div><h2>待办与异常</h2><p>先处理待审事项和发送失败，再查看处理记录。</p></div><button type="button" class="btn btn-outline btn-sm" :disabled="loading" @click="refresh">{{ loading ? '正在刷新…' : '刷新待办' }}</button></header>
    <p v-if="error" role="alert">待办加载失败：{{ error }}。当前数量未知，请刷新重试。</p>
    <p v-else-if="!data" role="status">正在读取待办…</p>
    <template v-if="data">
      <p class="queue-summary">待处理 {{ total }} 项 · 更新于 {{ fmtDateTime(data.observed_at) }}</p>
      <div class="queue-grid">
        <article v-for="queue in data.queues" :key="queue.key" class="queue-card" :class="{ attention: queue.count > 0 }">
          <h3>{{ queue.label }}</h3><strong class="queue-count">{{ queue.count }}</strong>
          <p>{{ queue.oldest_at ? `最早一项：${fmtDateTime(queue.oldest_at)}` : '当前没有待处理事项' }}</p>
          <button type="button" class="btn btn-primary btn-sm" :disabled="queue.count === 0 || !actions[queue.key]" @click="open(queue.key)">{{ actions[queue.key] || '暂无处理入口' }}</button>
        </article>
      </div>
      <p class="queue-note">按当前待审状态及邮件最终失败状态统计；自动重试中的邮件不计入失败待办。</p>
      <h3 class="receipt-heading">最近处理记录</h3>
      <p v-if="!data.recent_actions.length" class="queue-note">暂无这些事项的处理记录。</p>
      <ol v-else class="receipts"><li v-for="record in data.recent_actions" :key="record.id"><div><strong>{{ record.label }}</strong><p>{{ fmtDateTime(record.created_at) }}</p></div><button type="button" class="btn btn-outline btn-sm" @click="router.push(`/admin/operations?audit_id=${record.id}`)">查看处理记录 #{{ record.id }}</button></li></ol>
    </template>
  </section>
</template>

<style scoped>
.work-queue { margin-bottom: 20px; }
header, .receipts li { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
h2 { font-size: 20px; margin: 0 0 6px; } h3 { font-size: 15px; margin: 0; }
p { color: var(--sub); font-size: 13px; line-height: 1.6; margin: 5px 0; }
.queue-summary { margin: 14px 0; } .queue-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; }
.queue-card { border: 1px solid var(--line); padding: 16px; border-radius: 12px; min-width: 0; }
.queue-card.attention { border-color: #b4d7d1; background: #f3faf8; } .queue-count { display: block; font-size: 28px; margin: 8px 0; color: #0f766e; }
.btn { min-height: 44px; white-space: normal; } .queue-card .btn { width: 100%; margin-top: 10px; }
.queue-note { margin-top: 12px; } .receipt-heading { margin-top: 20px; }
.receipts { padding: 0; list-style: none; } .receipts li { padding: 12px 0; border-bottom: 1px solid var(--line); } .receipts strong { font-size: 14px; }
@media (min-width: 1200px) { .queue-grid { grid-template-columns: repeat(4,minmax(0,1fr)); } }
@media (max-width: 560px) { .queue-grid { grid-template-columns: minmax(0,1fr); } }
</style>
