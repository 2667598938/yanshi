<script setup>
import RefundCreditTerms from '../components/RefundCreditTerms.vue'
import { REFUND_STATUS } from '../utils/refund'
import { fmtDate, fmtDateTime } from '../utils/time'
import { productBenefit } from '../utils/productBenefit'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, CheckCircle2, Clock3, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { commerceApi } from '../api'
import RefundRequest from '../components/RefundRequest.vue'
import { useToast } from '../composables/useToast'

const route = useRoute()
const router = useRouter()
const { toast } = useToast()

const loading = ref(true)
const paymentOptions = ref(null)
const orders = ref([])
const order = ref(null)
const busy = ref(false)
const payLink = ref('')
const awaitingResult = ref(false)
const loadFailed = ref(false)
let linkTimer
let active = true

const orderNo = computed(() => route.params.orderNo || '')
const mode = computed(() => paymentOptions.value?.payment_mode)
const paymentAvailable = computed(() => paymentOptions.value?.purchasable === true)
const isSandbox = computed(() => paymentAvailable.value && mode.value === 'sandbox')
const onlineChannelName = computed(
  () => ({ wechat: '微信支付', alipay: '支付宝支付' })[mode.value] || '',
)
const onlineProvider = computed(() =>
  paymentAvailable.value && onlineChannelName.value ? mode.value : '',
)
const onlineLabel = computed(() =>
  onlineProvider.value === 'wechat' ? '打开微信支付' : '前往支付宝支付',
)
const canPay = computed(
  () => order.value && order.value.payment_status !== 'paid' && order.value.status === 'pending',
)
const processing = computed(
  () => awaitingResult.value || order.value?.payment_status === 'processing',
)
const awaitingGrant = computed(
  () => order.value?.status === 'paid' && order.value.fulfillment_status !== 'done',
)
const pendingPayment = computed(() => {
  const pending = order.value?.payments?.filter((p) => p.status === 'pending') || []
  return pending.length === 1 ? pending[0] : null
})
const onlinePending = computed(
  () => processing.value && ['wechat', 'alipay'].includes(pendingPayment.value?.provider),
)
const canContinue = computed(() => {
  if (order.value?.coupon_expired || awaitingResult.value || loadFailed.value) return false
  if (!processing.value) return order.value?.payment_status === 'pending'
  return pendingPayment.value?.provider === mode.value && pendingPayment.value?.resume_available
})
const canRefund = computed(
  () =>
    order.value &&
    ['paid', 'fulfilled', 'partially_refunded'].includes(order.value.status) &&
    !order.value.refunds?.some((r) => ['processing', 'approved', 'requested'].includes(r.status)),
)

const STATUS = {
  pending: '待支付',
  paid: '已支付',
  fulfilled: '已开通',
  closed: '已关闭',
  refunded: '已退款',
  partially_refunded: '部分退款',
}

function clearPayLink() {
  clearTimeout(linkTimer)
  payLink.value = ''
}

async function load() {
  loading.value = true
  clearPayLink()
  try {
    if (orderNo.value) {
      const [availability, selected] = await Promise.all([
        commerceApi.products().catch(() => null),
        commerceApi.order(orderNo.value),
      ])
      paymentOptions.value = availability
      order.value = selected
      awaitingResult.value = false
    } else {
      orders.value = await commerceApi.orders()
    }
    loadFailed.value = false
  } catch (e) {
    loadFailed.value = true
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function refreshPayment() {
  if (!active || busy.value || loading.value) return
  if (!awaitingResult.value && !awaitingGrant.value && !onlinePending.value) {
    return load()
  }
  busy.value = true
  clearPayLink()
  try {
    order.value = await commerceApi.syncPayment(order.value.order_no)
    awaitingResult.value = false
    loadFailed.value = false
    if (processing.value) toast('渠道尚未确认到账，请稍后再查')
  } catch (e) {
    // 查单超时期间回调仍可能到达，只重读本地订单。
    if (!active) return
    await load()
    if (onlinePending.value) awaitingResult.value = true
    if (order.value?.status !== 'fulfilled')
      toast(e.status ? e.message : '暂时无法核实支付，请稍后刷新')
  } finally {
    busy.value = false
  }
}

function onReturn() {
  if (document.visibilityState === 'visible' && processing.value) refreshPayment()
}

async function sandboxPay() {
  if (busy.value || !isSandbox.value || !canPay.value || !canContinue.value) return
  busy.value = true
  try {
    await commerceApi.pay(order.value.order_no, 'sandbox')
    order.value = await commerceApi.sandboxPay(order.value.order_no)
    toast('沙箱支付成功，订单已履约')
  } catch (e) {
    toast(e.message)
    await load()
  } finally {
    busy.value = false
  }
}

async function onlinePay() {
  if (busy.value || !onlineProvider.value || !canPay.value || !canContinue.value) return
  busy.value = true
  awaitingResult.value = true
  clearPayLink()
  try {
    const result = await commerceApi.pay(order.value.order_no, onlineProvider.value)
    if (!active) return
    if (!result.payment_url || result.expires_in <= 0) throw new Error('支付链接已失效，请刷新订单')
    payLink.value = result.payment_url
    linkTimer = setTimeout(clearPayLink, result.expires_in * 1000)
    if (result.payment_url.startsWith('http')) window.location.href = result.payment_url
    else window.open(result.payment_url, '_blank', 'noopener')
    toast('请在原支付页面完成付款，返回后刷新支付状态')
  } catch {
    if (!active) return
    toast('支付结果待核实，请刷新原订单，切勿重复付款')
    await load()
  } finally {
    busy.value = false
  }
}

async function cancelOrder() {
  if (busy.value) return
  busy.value = true
  try {
    order.value = await commerceApi.cancelOrder(order.value.order_no)
    toast('订单已取消')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

onMounted(async () => {
  document.addEventListener('visibilitychange', onReturn)
  await load()
  if (onlinePending.value) await refreshPayment()
})
onUnmounted(() => {
  active = false
  document.removeEventListener('visibilitychange', onReturn)
  clearPayLink()
})
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.push('/vip')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">{{ orderNo ? '订单详情' : '我的订单' }}</div>
      <button class="back" @click="router.push('/vip')"><ReceiptText :size="18" /></button>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取订单中…</div>
      <div v-else-if="loadFailed && !order" class="empty">
        <p>暂时无法读取订单，请稍后重试。</p>
        <button class="ghost" @click="load">重新读取</button>
      </div>

      <template v-else-if="order">
        <div class="card order-card">
          <div class="row">
            <span class="label">订单号</span>
            <span class="mono">{{ order.order_no }}</span>
          </div>
          <div class="row">
            <span class="label">商品</span>
            <span>{{ order.product.title }}</span>
          </div>
          <div class="row">
            <span class="label">金额</span>
            <span class="amount">{{ fmt(order.amount_cents) }}</span>
          </div>
          <div v-if="order.discount_cents" class="row">
            <span class="label">折扣券</span>
            <span class="hint">
              {{ order.coupon_code }} · 原价 {{ fmt(order.original_amount_cents) }}，抵扣
              {{ fmt(order.discount_cents) }}
            </span>
          </div>
          <div class="row">
            <span class="label">状态</span>
            <span class="status" :class="order.status">
              {{ processing ? '支付核实中' : STATUS[order.status] || order.status }}
            </span>
          </div>
          <div v-if="order.fulfilled_at" class="row">
            <span class="label">开通时间（本地）</span>
            <span>{{ fmtDateTime(order.fulfilled_at) }}</span>
          </div>
          <p v-if="order.product.kind === 'membership'" class="hint">
            会员有效期增加 {{ order.product.days }} 天；到期不自动续费。
          </p>
          <p v-else-if="order.product.kind === 'token'" class="hint">
            {{ productBenefit(order.product) }}
          </p>
        </div>

        <div v-if="awaitingGrant" class="card pay-card">
          <div class="pay-title"><Clock3 :size="18" />已付款，等待开通</div>
          <p class="hint">无需再次付款。可刷新开通结果，或联系订单客服。</p>
          <button class="ghost" :disabled="busy" @click="refreshPayment">刷新开通结果</button>
        </div>
        <div v-else-if="canPay" class="card pay-card">
          <div class="pay-title">
            <Clock3 :size="18" />{{
              order.coupon_expired ? '优惠已失效' : processing ? '正在确认支付结果' : '待支付'
            }}
          </div>
          <p v-if="order.coupon_expired" class="hint">
            请勿付款。可先取消这笔订单，再重新选择商品和优惠。
          </p>
          <p v-else-if="processing" class="hint">
            请刷新支付状态核对原订单。如果已经付款，切勿再次付款。如长时间没有更新，请联系客服。
          </p>
          <p v-else-if="isSandbox" class="hint">
            当前为沙箱模式：点击下面按钮会走真实订单/回调/履约链路，但不会产生真实扣款。
          </p>
          <p v-else-if="onlineProvider" class="hint">
            付款后可返回这里核对结果，以支付渠道确认的到账信息为准。
          </p>
          <p v-else-if="onlineChannelName" class="hint">{{ onlineChannelName }}暂未开放。</p>
          <p v-else-if="!paymentOptions" class="hint">暂时无法确认支付渠道，订单保持待支付。</p>
          <p v-else class="hint">在线购买尚未开放；订单不会自动扣费，可联系管理员或使用邀请码。</p>
          <button
            v-if="canContinue && isSandbox"
            class="primary"
            :disabled="busy"
            @click="sandboxPay"
          >
            {{ busy ? '处理中…' : '沙箱模拟支付' }}
          </button>
          <button
            v-else-if="canContinue && onlineProvider"
            class="primary"
            :disabled="busy"
            @click="onlinePay"
          >
            {{ busy ? '处理中…' : processing ? '继续原支付' : onlineLabel }}
          </button>
          <p v-if="payLink && onlineProvider" class="hint pay-link">
            若未自动打开，<a :href="payLink" target="_blank" rel="noopener">手动继续支付</a>
          </p>
          <button
            v-if="!paymentOptions || processing || loadFailed"
            class="ghost"
            :disabled="busy"
            @click="refreshPayment"
          >
            {{ busy ? '正在核实…' : '刷新支付状态' }}
          </button>
          <button
            v-if="order.payment_status === 'pending' && !processing && !loadFailed"
            class="ghost"
            :disabled="busy"
            @click="cancelOrder"
          >
            取消订单
          </button>
        </div>

        <button
          class="ghost"
          @click="router.push({ path: '/support', state: { supportOrder: order.order_no } })"
        >
          联系订单客服
        </button>

        <div v-if="canRefund" class="card pay-card">
          <div class="pay-title"><RotateCcw :size="18" />申请退款</div>
          <RefundRequest :key="order.order_no" :order-no="order.order_no" @submitted="load" />
        </div>

        <div v-for="refund in order.refunds || []" :key="refund.refund_no" class="card refund-item">
          <div class="row">
            <span class="label">退款单</span>
            <span class="mono">{{ refund.refund_no }}</span>
          </div>
          <div class="row">
            <span class="label">金额</span><span>{{ fmt(refund.amount_cents) }}</span>
          </div>
          <div class="row">
            <span class="label">状态</span
            ><span>{{ REFUND_STATUS[refund.status] || '待核对' }}</span>
          </div>
          <div v-if="refund.benefit_units != null" class="row">
            <span class="label">申请收回</span
            ><span
              >{{ refund.benefit_units }}
              {{ order.product.kind === 'token' ? 'Token' : '会员天数' }}</span
            >
          </div>
          <RefundCreditTerms v-if="order.product.kind === 'token'" :record="refund" />
          <div v-if="refund.held_units" class="row">
            <span class="label">退款冻结</span><span>{{ refund.held_units }} Token</span>
          </div>
        </div>
      </template>

      <template v-else>
        <div v-if="!orders.length" class="empty">
          <CheckCircle2 :size="34" />
          <p>还没有订单。会员与 Token 商品会在开放购买后显示在这里。</p>
        </div>
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="card order-row"
          @click="router.push(`/orders/${item.order_no}`)"
        >
          <div>
            <div class="order-title">{{ item.product.title }}</div>
            <div class="order-sub">{{ item.order_no }} · {{ fmtDate(item.created_at) }}</div>
          </div>
          <div class="order-right">
            <div class="amount">{{ fmt(item.amount_cents) }}</div>
            <div class="status" :class="item.status">
              {{
                item.payment_status === 'processing'
                  ? '支付核实中'
                  : STATUS[item.status] || item.status
              }}
            </div>
          </div>
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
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
  flex: 1;
  font-size: 17px;
  font-weight: 800;
}
.page {
  padding: 10px 16px 32px;
  display: grid;
  gap: 12px;
}
.card {
  background: #fff;
  border-radius: 18px;
  padding: 16px;
  box-shadow: var(--shadow-soft);
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 0;
  font-size: 14px;
  border-bottom: 1px solid var(--line);
}
.row:last-child {
  border-bottom: none;
}
.label {
  color: var(--faint);
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  word-break: break-all;
}
.amount {
  font-weight: 800;
  color: #b45309;
}
.status {
  font-weight: 700;
  font-size: 13px;
}
.status.fulfilled,
.status.paid {
  color: #15803d;
}
.status.pending {
  color: #b45309;
}
.status.refunded,
.status.partially_refunded {
  color: #6b7280;
}
.hint {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--faint);
}
.primary,
.ghost {
  width: 100%;
  margin-top: 12px;
  border: none;
  border-radius: 12px;
  padding: 12px;
  font-weight: 800;
  cursor: pointer;
}
.primary {
  color: #fff;
  background: linear-gradient(120deg, #4f46e5, #312e81);
}
.primary:disabled,
.ghost:disabled {
  opacity: 0.55;
}
.ghost {
  color: #4f46e5;
  background: #eef2ff;
}
textarea {
  width: 100%;
  margin-top: 10px;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px;
  min-height: 74px;
  font: inherit;
  box-sizing: border-box;
  resize: vertical;
}
.pay-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 800;
}
.order-row {
  width: 100%;
  border: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  text-align: left;
  cursor: pointer;
}
.order-title {
  font-weight: 750;
}
.order-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--faint);
}
.order-right {
  text-align: right;
  display: grid;
  gap: 4px;
}
.empty {
  padding: 64px 20px;
  text-align: center;
  color: var(--faint);
  line-height: 1.8;
}
</style>

<style scoped>
.ub-r2 {
  min-width: 0;
}
.ub-r2 :is(a, button, input, textarea, select, [tabindex]):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-r2 .tnum {
  font-variant-numeric: tabular-nums;
}
@keyframes ub-local-in {
  from {
    opacity: 0.5;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-r2 :is(.order-card, .pay-card) {
  border: 1px solid var(--line);
  border-radius: 16px;
}
.ub-r2 :is(.amount, .mono) {
  font-variant-numeric: tabular-nums;
}
.ub-r2 .amount {
  letter-spacing: -0.02em;
}
.ub-r2 .row {
  gap: 10px;
}
.ub-r2 .order-row {
  padding-block: 14px;
  gap: 10px;
}
.ub-r2 :is(.order-title, .order-sub, .pay-link) {
  overflow-wrap: anywhere;
}
.ub-r2 .order-right {
  flex-shrink: 0;
}
.ub-r2 :is(.primary, .ghost) {
  min-height: 42px;
}
.ub-r2 .refund-item {
  border-radius: 10px;
}
</style>
