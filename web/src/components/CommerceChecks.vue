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
const importing = ref(false)
const exceptions = ref(false)
const provider = ref('wechat')
const file = ref(null)
const history = ref(null)
const batch = ref(null)
const orderLabels = {
  closed: '已关单',
  paid: '已支付',
  fulfilled: '已履约',
  refunded: '已退款',
  partially_refunded: '已部分退款',
}
const sources = { webhook: '渠道通知', query: '主动查单', reconciliation: '批量对账' }
function utcTime(value) {
  return value ? value.slice(0, 19).replace('T', ' ') + ' UTC' : '—'
}
const labels = {
  remote_only: '仅账单有记录',
  local_only: '仅本地有记录',
  fee_unknown: '手续费未知',
  duplicate: '账单重复',
  duplicate_paid: '重复到账',
  paid_after_close: '关单后到账',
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
  if (busy.value || (!day.value && !exceptions.value)) return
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
  const data = exceptions.value
    ? await api.pendingReceipts(start)
    : batch.value
      ? await api.bill(batch.value.id, start)
      : await api.checks(day.value, start)
  report.value = data
  offset.value = start
}
function clearReport() {
  history.value = null
  batch.value = null
  file.value = null
  report.value = null
  notes.value = {}
}
function toggleMode() {
  clearReport()
  importing.value = !importing.value
}
function toggleExceptions() {
  clearReport()
  exceptions.value = !exceptions.value
  if (exceptions.value) action(() => read(0))
}
async function openBill(bill) {
  notes.value = {}
  report.value = null
  batch.value = bill
  await read(0)
}
function upload() {
  action(async () => {
    if (file.value.size > 2 * 1024 * 1024) return toast('账单超过 2 MiB')
    const bill = await api.importBill(provider.value, day.value, file.value)
    history.value = null
    await openBill(bill)
  })
}
function listBills() {
  action(async () => {
    history.value = await api.bills(day.value)
  })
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
    delete notes.value[row.subject]
    await read(
      exceptions.value && report.value.items.length === 1
        ? Math.max(0, offset.value - 50)
        : offset.value,
    )
  })
}
function download() {
  action(async () => {
    const blob = batch.value
      ? await api.exportBill(batch.value.id)
      : await api.exportChecks(day.value)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = batch.value ? 'bill-' + batch.value.id + '.csv' : 'checks-' + day.value + '.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  })
}
</script>
<template>
  <section class="card checks">
    <h3>渠道对账</h3>
    <p v-if="exceptions">
      列出所有日期的待复核到账，最早收到的排在前面。请按渠道交易号核对原始账单。记录复核不会发放权益、退款或重新开单。
    </p>
    <p v-else-if="!importing">
      按本地流水创建日（UTC）核对签名查单结果，仅供复核。渠道手续费和实际结算以商户账单为准。
    </p>
    <p v-else>
      按北京时间核对当日支付和退款成功流水。导入仅供复核，不会自动调账。跨日到账请对照相邻日期。
    </p>
    <fieldset :disabled="busy">
      <div class="bar">
        <input
          v-if="!exceptions"
          v-model="day"
          aria-label="对账日期"
          type="date"
          @change="clearReport"
        />
        <button
          v-if="!importing"
          class="ghost small"
          :disabled="!day && !exceptions"
          @click="action(() => read(0))"
        >
          {{ exceptions ? '刷新待复核记录' : '查看对账' }}
        </button>
        <button v-if="!importing" class="ghost small" @click="toggleExceptions">
          {{ exceptions ? '返回渠道查单' : '待复核到账' }}
        </button>
        <button v-if="!exceptions" class="ghost small" @click="toggleMode">
          {{ importing ? '返回渠道查单' : '商户账单' }}
        </button>
        <button v-if="importing" class="ghost small" :disabled="!day" @click="listBills">
          查看当日批次
        </button>
        <template v-if="report && !exceptions">
          <button v-if="report.enabled" class="primary small" @click="run">核对下一批</button>
          <span v-else-if="!importing">渠道查询未启用</span>
          <button class="ghost small" :disabled="!checked" @click="download">
            {{ importing ? '下载本批核对 CSV' : '下载已查记录 CSV' }}
          </button>
        </template>
      </div>
      <template v-if="importing">
        <details>
          <summary>账单格式与限制</summary>
          <p>
            UTF-8 CSV，最多 2 MiB、5000
            笔。微信支持直连交易账单明细。支付宝请按下列列名整理，金额与手续费以元计，手续费未知留空。交易状态填
            SUCCESS 或 REFUND，退款需原交易号，币种 CNY。
          </p>
          <code
            >交易时间,应用ID,商户号,交易状态,商户订单号,渠道交易号,商户退款单号,渠道退款号,币种,订单金额,申请退款金额,手续费</code
          >
        </details>
        <div class="bar">
          <select v-model="provider" aria-label="账单渠道" @change="clearReport">
            <option value="wechat">微信</option>
            <option value="alipay">支付宝</option>
          </select>
          <input
            :key="day + provider"
            type="file"
            aria-label="商户账单文件"
            accept=".csv,text/csv"
            @change="file = $event.target.files[0]"
          />
          <button class="primary small" :disabled="!file || !day" @click="upload">导入核对</button>
        </div>
        <p v-if="history && !history.length">当日尚无导入记录</p>
        <div class="bar">
          <button
            v-for="b in history"
            :key="b.id"
            class="ghost small"
            @click="action(() => openBill(b))"
          >
            #{{ b.id }} {{ b.provider === 'wechat' ? '微信' : '支付宝' }} · {{ b.rows }} 笔 ·
            {{ b.created_at }}
          </button>
        </div>
        <template v-if="batch">
          <p>
            批次 #{{ batch.id }} · {{ batch.provider === 'wechat' ? '微信' : '支付宝' }} · 导入人
            #{{ batch.actor_id }} · {{ batch.created_at }}
          </p>
          <small>SHA-256 {{ batch.digest }}</small>
          <p>
            账单原始合计（含重复项） · 支付 {{ batch.payment_cents }} 分 · 退款
            {{ batch.refund_cents }} 分 · 手续费
            {{ batch.fee_yuan == null ? '未知' : batch.fee_yuan + ' 元' }}。不代表结算额或利润。
          </p>
        </template>
      </template>
      <template v-if="report">
        <p v-if="exceptions">
          待复核 {{ checked }} 笔 · 重复到账 {{ report.counts.duplicate_paid || 0 }} 笔 · 关单后到账
          {{ report.counts.paid_after_close || 0 }} 笔
        </p>
        <p v-else>
          已建记录 {{ checked }} / {{ report.total }} 笔 · 相符 {{ report.counts.matched || 0 }} 笔
        </p>
        <article v-for="r in report.items" :key="r.subject">
          <strong>{{ labels[r.status] || r.status }}</strong> ·
          {{ r.provider === 'wechat' ? '微信' : '支付宝' }} · {{ r.order_no }} {{ r.refund_no }}
          <template v-if="r.status === 'duplicate_paid' || r.status === 'paid_after_close'">
            <p>
              原单{{ orderLabels[r.local_status] || r.local_status }} · 应付 {{ r.local_cents }} 分
              · 本次到账 {{ r.remote_cents }} 分 {{ r.currency }}
            </p>
            <small v-if="r.trade_no"
              >原交易 · {{ r.original_provider === 'wechat' ? '微信' : '支付宝' }} ·
              {{ r.trade_no }}</small
            >
            <small>异常交易 · {{ r.remote_trade }}</small>
            <small v-if="r.closed_at">关单时间 · {{ utcTime(r.closed_at) }}</small>
            <small>记录时间 · {{ utcTime(r.checked_at) }}</small>
            <small>{{ sources[r.source] || r.source }} · {{ r.event_id }}</small>
          </template>
          <template v-else>
            <p>
              本地 {{ r.local_status || '未知' }} {{ r.local_cents ?? '—' }} 分 ·
              {{ importing ? '账单' : '渠道' }} {{ r.remote_status || '未知' }}
              {{ r.remote_cents ?? '—' }} 分
            </p>
            <small
              >流水 {{ r.trade_no || '—' }} / {{ r.remote_trade || '待核' }} ·
              {{ r.checked_at }}</small
            >
          </template>
          <small v-if="batch"
            >本地 {{ r.local_time || '—' }} · 账单 {{ r.remote_time || '—' }} · 手续费
            {{ r.fee_yuan == null ? '未知' : r.fee_yuan + ' 元' }}</small
          >
          <small v-if="batch && r.refund_no"
            >原交易 {{ r.local_payment || '—' }} / {{ r.payment_trade || '—' }} · 原单
            {{ r.local_order_cents ?? '—' }} / {{ r.order_cents ?? '—' }} 分</small
          >
          <p v-if="r.reviewer_id">
            复核人 #{{ r.reviewer_id }} · {{ utcTime(r.reviewed_at) }} · {{ r.note }}
          </p>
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
details {
  margin: 0.8rem 0;
}
input,
select {
  box-sizing: border-box;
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
