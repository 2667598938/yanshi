<script setup>
import './admin-unbound.css'
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { RefreshCw } from 'lucide-vue-next'
import { adminApi } from '../api'
import { useToast } from '../composables/useToast'
const router = useRouter()
const { toast } = useToast()
const rows = ref([])
const status = ref('all')
const busy = ref(null)
const labels = {
  pending: '等待发送',
  sending: '发送中',
  sent: '已发送',
  retry: '等待重试',
  failed: '发送失败',
  cancelled: '已取消',
}
function pick(next) {
  status.value = next
  load()
}
async function load() {
  try {
    rows.value = await adminApi.emailJobs(status.value)
  } catch (error) {
    toast(error.message)
  }
}
async function retry(row) {
  if (busy.value) return
  busy.value = row.id
  try {
    await adminApi.retryEmail(row.id)
    toast('已重新入队')
    await load()
  } catch (error) {
    toast(error.message)
  } finally {
    busy.value = null
  }
}
onMounted(load)
</script>
<template>
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="ub-btn ub-btn--ghost" @click="router.back()">返回</button>
      <div class="nav-title">通知邮件任务</div>
    </div>
    <div class="page">
      <div class="tools">
        <div class="pill-row" role="group" aria-label="邮件状态">
          <button class="ub-pill" :class="{ active: status === 'all' }" @click="pick('all')">
            全部状态
          </button>
          <button
            v-for="(label, key) in labels"
            :key="key"
            class="ub-pill"
            :class="{ active: status === key }"
            @click="pick(key)"
          >
            {{ label }}
          </button>
        </div>
        <button class="icon-btn" title="刷新" aria-label="刷新" @click="load">
          <RefreshCw :size="16" />
        </button>
      </div>
      <div v-if="!rows.length" class="ub-empty">还没有邮件任务，有通知要发时会出现在这里</div>
      <div v-for="row in rows" :key="row.id" class="ub-card email-row">
        <div class="email-top">
          <strong>{{ row.subject }}</strong>
          <span class="ub-tag" :class="'st-' + row.status">{{ labels[row.status] }}</span>
        </div>
        <p>{{ row.recipient }} · 已尝试{{ row.attempts }}次</p>
        <p v-if="row.last_error" class="err">{{ row.last_error }}</p>
        <button
          v-if="['failed', 'retry'].includes(row.status)"
          class="ub-btn ub-btn--primary ub-btn--sm"
          :disabled="!!busy"
          @click="retry(row)"
        >
          重新发送
        </button>
      </div>
    </div>
  </div>
</template>
<style scoped>
.tools {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  flex: 1;
  min-width: 0;
}
.icon-btn {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: 10px;
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.email-row {
  margin-top: 14px;
  padding: 18px;
  overflow-wrap: anywhere;
}
.email-row p {
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.5;
}
.email-row .err {
  color: var(--ub-danger);
}
.email-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.email-top strong {
  font-size: 15px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.ub-tag {
  flex-shrink: 0;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: var(--ub-weight-heading);
  background: var(--ub-blue-soft);
  color: var(--ub-sub);
}
.ub-tag.st-sent {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.st-sending {
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
}
.ub-tag.st-failed {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.ub-tag.st-retry {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .tools{gap:8px;flex-wrap:wrap;}.ub-studio .email-row{padding-block:13px;}.ub-studio .email-top{gap:8px;flex-wrap:wrap;}.ub-studio .err,.ub-studio .key{overflow-wrap:anywhere;}.ub-studio .err{border-inline-start:3px solid var(--ub-danger);padding-inline-start:8px;}.ub-studio .ub-pill{min-height:36px;}
</style>
