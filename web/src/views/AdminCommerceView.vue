<script setup>
import { useReviewQueue } from '../composables/useReviewQueue'
import RefundCreditTerms from '../components/RefundCreditTerms.vue'
import { fmtDate } from '../utils/time'
import { REFUND_STATUS, needsManualReview } from '../utils/refund'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, CircleDollarSign, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { adminCommerceApi } from '../api'
import ProductShelf from '../components/ProductShelf.vue'
import { askConfirm } from '../composables/useConfirm'
import CommerceChecks from '../components/CommerceChecks.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const config = ref(null)
const products = ref([])
const orders = ref([])
const {
  rows: refunds,
  total,
  cursor,
  more,
  loadingMore,
  refresh,
} = useReviewQueue({
  read: adminCommerceApi.refunds,
  history: adminCommerceApi.refunds,
  status: 'requested',
  key: 'refund_no',
  toast,
})
const finance = ref(null)
const mode = ref('manual')
const saving = ref(false)
const tab = ref('商品')
const orderState = {
  pending: '待支付',
  paid: '已支付',
  fulfilled: '已开通',
  closed: '已关闭',
  refunded: '已退款',
  partially_refunded: '部分退款',
}
const grantState = { none: '未发放', pending: '待发放', done: '已发放', failed: '发放失败' }
const modeNames = {
  disabled: '关闭购买',
  manual: '人工收款',
  sandbox: '模拟支付',
  wechat: '微信支付',
  alipay: '支付宝',
}
const modeLabel = computed(() => modeNames[config.value?.payment_mode] || '未设置')
const failed = ref([])
async function load() {
  loading.value = true
  failed.value = []
  const sections = [
    ['收款设置', config, adminCommerceApi.config],
    ['商品', products, adminCommerceApi.products],
    ['订单与退款', orders, adminCommerceApi.orders],
    ['订单与退款', null, refresh],
    ['对账', finance, adminCommerceApi.finance],
  ]
  try {
    await Promise.all(
      sections.map(async ([area, target, read]) => {
        try {
          const result = await read()
          if (target) target.value = result
        } catch {
          if (!failed.value.includes(area)) failed.value.push(area)
        }
      }),
    )
    if (config.value) mode.value = config.value.payment_mode
  } finally {
    loading.value = false
  }
}

const reviewing = ref(false)
let refreshingRefunds = false
// Recheck with the server before changing which refund actions are available.
async function refreshRefunds() {
  if (loading.value || reviewing.value || refreshingRefunds) return
  refreshingRefunds = true
  try {
    await refresh()
  } catch {
    toast('未能更新退款期限，请刷新后核对')
  } finally {
    refreshingRefunds = false
  }
}

async function saveMode() {
  if (saving.value || mode.value === config.value.payment_mode) return
  if (
    !(await askConfirm(
      '将收款方式从「' +
        modeLabel.value +
        '」切换为「' +
        modeNames[mode.value] +
        '」？请先核对尚未完成的订单。',
      { confirmLabel: '确认切换' },
    ))
  )
    return
  saving.value = true
  try {
    await adminCommerceApi.setConfig(mode.value)
    toast('支付模式已保存')
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function review(refund, decision) {
  if (reviewing.value) return
  if (
    decision === 'approve' &&
    !(await askConfirm(
      '请核对订单 ' +
        refund.order_no +
        '，原路退回 ' +
        fmt(refund.amount_cents) +
        '，拟收回 ' +
        (refund.benefit_units ?? '原单剩余') +
        (refund.benefit_kind === 'token' ? ' Token' : ' 天会员') +
        (refund.benefit_kind === 'token' && refund.benefit_units && refund.credit?.expires_at
          ? '。若渠道退款失败，过期额度不会退回'
          : '') +
        '。确认符合退款约定并继续？',
      { confirmLabel: '确认退款', danger: true },
    ))
  )
    return
  if (
    decision === 'reject' &&
    !(await askConfirm('驳回订单 ' + refund.order_no + ' 的退款申请？', {
      confirmLabel: '确认驳回',
      danger: true,
    }))
  )
    return
  reviewing.value = true
  try {
    const result = await adminCommerceApi.reviewRefund(
      refund.refund_no,
      decision,
      '后台审核',
      refund.benefit_units,
    )
    if (decision === 'reject') toast('退款已驳回')
    else if (result.status === 'processing') toast('渠道退款处理中，稍后同步结果')
    else if (result.status === 'success') toast('退款已确认，权益已处理')
    else toast('退款未成功，请核对渠道结果')
  } catch (e) {
    toast(e.message)
  } finally {
    reviewing.value = false
    await load()
  }
}

async function syncRefund(refund) {
  try {
    const result = await adminCommerceApi.syncRefund(refund.refund_no)
    toast(
      result.status === 'success'
        ? '渠道退款已到账，权益已收回'
        : result.status === 'failed'
          ? '渠道退款失败，请人工核对'
          : '渠道仍在处理中',
    )
    await load()
  } catch (e) {
    toast(e.message)
  }
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

onMounted(load)
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">商品与收款</div>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">正在读取…</div>
      <template v-else>
        <nav class="areas" aria-label="商品与收款">
          <button
            v-for="name in ['商品', '订单与退款', '对账', '收款设置']"
            :key="name"
            :aria-pressed="tab === name"
            @click="tab = name"
          >
            {{ name
            }}<small
              v-if="
                name === '订单与退款' && (total || refunds.some((r) => r.status === 'requested'))
              "
            >
              · 待办 {{ total ?? '' }}</small
            >
          </button>
        </nav>
        <div v-if="failed.includes(tab)" class="card" role="alert">
          <p>暂时无法读取{{ tab }}，其他栏目仍可使用。</p>
          <button class="ghost" @click="load">重新读取</button>
        </div>
        <ProductShelf v-if="!failed.includes('商品')" v-show="tab === '商品'" v-model="products" />
        <section v-if="!failed.includes('订单与退款')" v-show="tab === '订单与退款'">
          <div class="inline">
            <router-link class="ghost small" to="/admin/manual-orders">人工订单审核</router-link>
          </div>
          <div class="card">
            <div class="section-title"><ReceiptText :size="18" />订单</div>
            <div v-if="!orders.length" class="empty small">暂无订单</div>
            <div v-for="o in orders" :key="o.order_no" class="row">
              <div>
                <div class="title">{{ o.product.title }} · {{ fmt(o.amount_cents) }}</div>
                <div class="sub">
                  {{ o.order_no }} · {{ orderState[o.status] || '待核实' }} ·
                  {{ fmtDate(o.created_at) }}
                </div>
              </div>
              <span class="badge">{{ grantState[o.fulfillment_status] || '待核实' }}</span>
            </div>
          </div>

          <div class="card">
            <div class="section-title">
              <RotateCcw :size="18" />退款 ·
              {{ total === null ? '仅显示近期记录' : '待审 ' + total }}
            </div>
            <button v-if="cursor" class="ghost small" :disabled="loadingMore" @click="more">
              加载更多待审
            </button>
            <div v-if="!refunds.length" class="empty small">暂无退款申请</div>
            <div v-for="r in refunds" :key="r.refund_no" class="row">
              <div>
                <div class="title">{{ fmt(r.amount_cents) }} · {{ r.reason }}</div>
                <div class="sub">{{ r.refund_no }} · {{ REFUND_STATUS[r.status] || '待核实' }}</div>
                <div class="sub">
                  {{ r.order_no }} · 申请收回 {{ r.benefit_units ?? '待核' }}
                  {{ r.benefit_kind === 'token' ? '点 AI 额度' : '会员天数' }}
                </div>
                <RefundCreditTerms
                  v-if="r.benefit_kind === 'token'"
                  :record="r"
                  @elapsed="refreshRefunds"
                />
                <div v-if="r.held_units" class="sub">
                  已冻结 {{ r.held_units }} Token，等待渠道确认
                </div>
              </div>
              <div v-if="r.status === 'requested'" class="actions">
                <button
                  v-if="!needsManualReview(r)"
                  class="primary small"
                  @click="review(r, 'approve')"
                >
                  通过
                </button>
                <button class="ghost small" @click="review(r, 'reject')">驳回</button>
              </div>
              <div v-else-if="['processing', 'failed'].includes(r.status)" class="actions">
                <button class="primary small" @click="syncRefund(r)">查询退款结果</button>
                <button
                  v-if="r.status === 'failed' && !needsManualReview(r)"
                  class="ghost small"
                  @click="review(r, 'approve')"
                >
                  重试退款
                </button>
              </div>
            </div>
          </div>
        </section>
        <section v-if="!failed.includes('对账')" v-show="tab === '对账'">
          <div v-if="finance" class="metrics">
            <div class="metric">
              <span>订单</span><b>{{ finance.orders }}</b>
            </div>
            <div class="metric">
              <span>已发放</span><b>{{ finance.fulfilled }}</b>
            </div>
            <div class="metric">
              <span>实收</span><b>{{ fmt(finance.paid_cents) }}</b>
            </div>
            <div class="metric">
              <span>退款</span><b>{{ fmt(finance.refunded_cents) }}</b>
            </div>
            <div class="metric wide">
              <span>净额</span><b>{{ fmt(finance.net_cents) }}</b>
            </div>
          </div>
          <p v-if="finance" class="hint">
            {{ finance.note }} 在线订单 {{ finance.online_orders }} / 人工订单
            {{ finance.manual_orders }}；在线实收 {{ fmt(finance.online_paid_cents) }}，人工实收
            {{ fmt(finance.manual_paid_cents) }}。人工优惠或赠送不计入现金收入。
          </p>

          <CommerceChecks />
        </section>
        <div v-if="config && !failed.includes('收款设置')" v-show="tab === '收款设置'" class="card">
          <div class="section-title"><CircleDollarSign :size="18" />当前使用{{ modeLabel }}</div>
          <p class="hint">人工收款需要客服核实到账后再开通。模拟支付只供测试，不会扣款。</p>
          <div class="inline">
            <router-link class="ghost small" to="/admin/contacts">设置客服联系方式</router-link>
            <router-link class="ghost small" to="/admin/manual-orders">审核人工订单</router-link>
          </div>
          <div class="inline">
            <select v-model="mode" aria-label="收款方式" :disabled="saving">
              <option v-for="(name, key) in modeNames" :key="key" :value="key">{{ name }}</option>
            </select>
            <button
              class="primary small"
              :disabled="saving || config.payment_mode === mode"
              @click="saveMode"
            >
              切换收款方式
            </button>
          </div>
          <p class="hint">
            在线收款{{ config.online_enabled ? '已启用' : '未启用' }}。微信商户资料{{
              config.wechat_configured ? '已配置' : '未配置'
            }}，支付宝商户资料{{
              config.alipay_configured ? '已配置' : '未配置'
            }}。商户资料不全或在线收款未启用时，用户无法在线付款。
          </p>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.areas {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.areas button {
  border: 0;
  padding: 10px 12px;
  min-height: 42px;
  font-weight: 650;
  color: var(--sub);
  font-size: 14px;
  background: transparent;
  border-radius: 12px;
  cursor: pointer;
}
.areas button[aria-pressed='true'] {
  background: var(--primary);
  color: white;
}
@media (max-width: 500px) {
  .areas button {
    font-size: 13px;
    flex: 1 0 auto;
    padding: 9px 6px;
  }
}

.nav {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px 6px;
}
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.nav-title {
  font-size: 17px;
  font-weight: 800;
}
.page {
  padding: 10px 16px 36px;
  display: grid;
  gap: 12px;
}
.card {
  background: #fff;
  border-radius: 18px;
  padding: 16px;
  box-shadow: var(--shadow-soft);
}
.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 800;
  margin-bottom: 8px;
}
.sub-title {
  font-weight: 700;
  margin: 8px 0;
}
.hint {
  font-size: 12px;
  line-height: 1.7;
  color: var(--faint);
}
.inline {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
select,
input {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px;
  font: inherit;
  background: #fff;
  min-width: 0;
}
.primary,
.ghost {
  border: none;
  border-radius: 9px;
  padding: 9px 14px;
  font-weight: 700;
  cursor: pointer;
}
.primary {
  color: #fff;
  background: #4f46e5;
}
.ghost {
  color: #4f46e5;
  background: #eef2ff;
}
.small {
  padding: 7px 11px;
  font-size: 12px;
}
button:disabled {
  opacity: 0.55;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.metric {
  background: #fff;
  border-radius: 14px;
  padding: 12px;
  box-shadow: var(--shadow-soft);
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--faint);
}
.metric b {
  font-size: 16px;
  color: var(--text);
}
.metric.wide {
  grid-column: span 4;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.row:last-child {
  border-bottom: none;
}
.title {
  font-size: 13px;
  font-weight: 700;
}
.sub {
  font-size: 11px;
  color: var(--faint);
  margin-top: 3px;
}
.badge {
  font-size: 11px;
  padding: 4px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: var(--sub);
}
.actions {
  display: flex;
  gap: 6px;
}
.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.perks-input {
  width: 100%;
  box-sizing: border-box;
  margin-top: 8px;
}
.check-line {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--sub);
}
.divider {
  height: 1px;
  background: var(--line);
  margin: 8px 0;
}
.empty {
  padding: 48px 12px;
  text-align: center;
  color: var(--faint);
}
.empty.small {
  padding: 16px;
  font-size: 12px;
}
</style>

<style scoped>
.ub-studio {
  min-width: 0;
}
.ub-studio .card {
  border: 1px solid var(--line);
  border-radius: 15px;
}
.ub-studio :is(button, input, select, textarea, a):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-studio :is(.primary, .ghost, .danger, .btn-primary, .btn-outline) {
  min-height: 38px;
  transition:
    background-color 0.18s,
    border-color 0.18s;
}
.ub-studio :is(.actions, .end, .row-actions) {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio :is(.form, .form-grid, .grid, .grid2) > * {
  min-width: 0;
}
@media (max-width: 520px) {
  .ub-studio
    :is(
      input:not([type='checkbox']):not([type='radio']):not([type='color']):not([type='range']),
      select,
      textarea
    ) {
    font-size: 16px;
    max-width: 100%;
  }
  .ub-studio .card {
    padding-inline: 12px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-studio :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-studio .metrics {
  gap: 10px;
}
.ub-studio .metric {
  border-radius: 12px;
  border: 1px solid var(--line);
  font-variant-numeric: tabular-nums;
}
.ub-studio .row {
  gap: 10px;
  padding-block: 12px;
}
.ub-studio .title,
.ub-studio .sub {
  overflow-wrap: anywhere;
}
.ub-studio .check-line {
  min-height: 36px;
}
.ub-studio .perks-input {
  min-height: 72px;
}
.ub-studio .inline {
  gap: 8px;
  flex-wrap: wrap;
}
</style>
