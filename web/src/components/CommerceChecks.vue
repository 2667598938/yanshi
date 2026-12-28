<script setup>
import { computed, ref } from 'vue'
import { adminCommerceApi as api } from '../api'
import { useToast } from '../composables/useToast'
const { toast } = useToast()
const day = ref(new Date(Date.now() - 86400000).toISOString().slice(0, 10))
const busy = ref(false),
  report = ref(null),
  offset = ref(0),
  notes = ref({})
const labels = {
  matched: '相符',
  missing_payment: '到账未入账',
  mismatch: '单号、金额或状态不符',
  fulfillment: '履约异常',
  unavailable: '查单失败',
  pending: '渠道处理中',
  running: '核对中',
}
const checked = computed(() =>
  Object.values(report.value?.counts || {}).reduce((sum, x) => sum + x, 0),
)
async function action(work) {
  if (busy.value || !day.value) return
  busy.value = true
  try {
    await work()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
async function read(start) {
  const data = await api.checks(day.value, start)
  report.value = data
  offset.value = start
}
function clearReport() {
  report.value = null
  notes.value = {}
}
function run() {
  action(async () => {
    const result = await api.runChecks(day.value)
    await read(0)
    toast('本次核对 ' + result.count + ' 笔')
  })
}
function review(row) {
  action(async () => {
    await api.reviewCheck(row.subject, notes.value[row.subject].trim())
    await read(offset.value)
  })
}
function download() {
  action(async () => {
    const blob = await api.exportChecks(day.value)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'checks-' + day.value + '.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  })
}
</script>
<template>
  <section class="card checks">
    <h3>渠道对账</h3>
    <p>按本地流水创建日（UTC）核对签名查单结果，仅供复核。渠道手续费和实际结算以商户账单为准。</p>
    <fieldset :disabled="busy">
      <div class="bar">
        <input v-model="day" aria-label="对账日期" type="date" @change="clearReport" />
        <button class="ghost small" :disabled="!day" @click="action(() => read(0))">
          查看对账
        </button>
        <template v-if="report">
          <button v-if="report.enabled" class="primary small" @click="run">核对下一批</button>
          <span v-else>渠道查询未启用</span>
          <button class="ghost small" :disabled="!checked" @click="download">
            下载已查记录 CSV
          </button>
        </template>
      </div>
      <template v-if="report">
        <p>
          已建记录 {{ checked }} / {{ report.total }} 笔 · 相符 {{ report.counts.matched || 0 }} 笔
        </p>
        <article v-for="r in report.items" :key="r.subject">
          <strong>{{ labels[r.status] || r.status }}</strong> ·
          {{ r.provider === 'wechat' ? '微信' : '支付宝' }} · {{ r.order_no }} {{ r.refund_no }}
          <p>
            本地 {{ r.local_status }} {{ r.local_cents }} 分 · 渠道 {{ r.remote_status || '未知' }}
            {{ r.remote_cents ?? '—' }} 分
          </p>
          <small>流水 {{ r.trade_no }} / {{ r.remote_trade || '待核' }} · {{ r.checked_at }}</small>
          <p v-if="r.reviewer_id">复核人 #{{ r.reviewer_id }} · {{ r.note }}</p>
          <div v-else-if="!['matched', 'running'].includes(r.status)" class="bar">
            <input
              v-model="notes[r.subject]"
              aria-label="复核依据"
              maxlength="300"
              placeholder="填写复核依据，不含敏感信息"
            />
            <button class="ghost small" :disabled="!notes[r.subject]?.trim()" @click="review(r)">
              记录复核
            </button>
          </div>
        </article>
        <div v-if="checked > 50" class="bar">
          <button :disabled="!offset" @click="action(() => read(offset - 50))">上一页</button>
          <button :disabled="offset + 50 >= checked" @click="action(() => read(offset + 50))">
            下一页
          </button>
        </div>
      </template>
    </fieldset>
  </section>
</template>
<style scoped>
.checks {
  padding: 1rem;
  overflow-wrap: anywhere;
}
fieldset {
  border: 0;
  min-width: 0;
  padding: 0;
  margin: 0;
}
.bar {
  display: flex;
  gap: 0.6rem;
  align-items: center;
  flex-wrap: wrap;
}
input {
  min-width: 0;
  max-width: 100%;
  padding: 0.55rem;
  border: 1px solid var(--line, #bbb);
  border-radius: 0.45rem;
  background: transparent;
  color: inherit;
}
article {
  border-top: 1px solid var(--line, #ddd);
  padding: 0.7rem 0;
}
p,
small {
  font-size: 0.85rem;
  opacity: 0.85;
  display: block;
  margin: 0.5rem 0;
}
</style>
