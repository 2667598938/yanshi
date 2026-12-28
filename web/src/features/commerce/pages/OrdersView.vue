<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, CheckCircle2, Clock3, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { commerceApi } from '../../../api'
import { useToast } from '../../../shared/composables/useToast'

const route = useRoute()
const router = useRouter()
const { toast } = useToast()

const loading = ref(true)
const paymentOptions = ref(null)
const orders = ref([])
const order = ref(null)
const refundReason = ref('')
const busy = ref(false)
const payLink = ref('')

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
  () =>
    order.value &&
    order.value.order_no === orderNo.value &&
    order.value.payment_status !== 'paid' &&
    order.value.status === 'pending',
)
const refundSection = computed(
  () => order.value && ['paid', 'fulfilled', 'partially_refunded'].includes(order.value.status),
)

const quote = computed(() => order.value?.refund_quote)
const canRefund = computed(
  () =>
    refundSection.value &&
    order.value.order_no === orderNo.value &&
    quote.value?.state === 'available' &&
    Number.isSafeInteger(quote.value.amount_cents) &&
    quote.value.amount_cents > 0,
)
const REFUND_STATUS = {
  requested: '待审核',
  approved: '已审核',
  processing: '处理中',
  success: '退款成功',
  rejected: '已驳回',
  failed: '退款失败，待核对',
}

const STATUS = {
  pending: '待支付',
  paid: '已支付',
  fulfilled: '已开通',
  closed: '已关闭',
  refunded: '已退款',
  partially_refunded: '部分退款',
}

let generation = 0
onBeforeUnmount(() => {
  generation++
})
async function load() {
  const current = ++generation
  loading.value = true
  try {
    if (orderNo.value) {
      const [availability, selected] = await Promise.all([
        commerceApi.products().catch(() => null),
        commerceApi.order(orderNo.value),
      ])
      if (current !== generation) return
      paymentOptions.value = availability
      order.value = selected
    } else {
      const rows = await commerceApi.orders()
      if (current === generation) orders.value = rows
    }
  } catch (e) {
    if (current === generation) toast(e.message)
  } finally {
    if (current === generation) loading.value = false
  }
}

async function sandboxPay() {
  if (busy.value || !isSandbox.value || !canPay.value) return
  const current = generation
  const number = order.value.order_no
  busy.value = true
  try {
    await commerceApi.pay(number, 'sandbox')
    if (current !== generation) return
    const paid = await commerceApi.sandboxPay(number)
    if (current !== generation) return
    order.value = paid
    toast('沙箱支付成功，订单已履约')
  } catch (e) {
    if (current === generation) toast(e.message)
  } finally {
    busy.value = false
  }
}

async function onlinePay() {
  if (busy.value || !onlineProvider.value || !canPay.value) return
  const current = generation
  const number = order.value.order_no
  busy.value = true
  try {
    const result = await commerceApi.pay(number, onlineProvider.value)
    if (current !== generation) return
    payLink.value = result.payment_url
    if (result.payment_url.startsWith('http')) window.location.href = result.payment_url
    else window.open(result.payment_url, '_blank', 'noopener')
    toast('支付请求已创建，请完成支付后等待回调确认')
  } catch (e) {
    if (current === generation) toast(e.message)
  } finally {
    busy.value = false
  }
}

async function cancelOrder() {
  if (busy.value || !canPay.value) return
  const current = generation
  const number = order.value.order_no
  busy.value = true
  try {
    const cancelled = await commerceApi.cancelOrder(number)
    if (current !== generation) return
    order.value = cancelled
    toast('订单已取消，折扣券已释放')
  } catch (e) {
    if (current === generation) toast(e.message)
  } finally {
    busy.value = false
  }
}

async function requestRefund() {
  if (busy.value || !canRefund.value) return
  const current = generation
  const number = order.value.order_no
  const amount = quote.value.amount_cents
  const reason = refundReason.value.trim()
  if (reason.length < 2) {
    toast('请填写退款原因')
    return
  }
  busy.value = true
  try {
    const result = await commerceApi.refund(number, reason, amount)
    if (current !== generation) return
    toast(`已提交退款申请 ${result.refund_no}`)
    refundReason.value = ''
  } catch (e) {
    if (current === generation) toast(e.message)
  } finally {
    if (current === generation) {
      // 提交响应或回读丢失时不再沿用旧上限。
      order.value = { ...order.value, refund_quote: { state: 'refresh' } }
      await load()
    }
    busy.value = false
  }
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

watch(
  orderNo,
  () => {
    order.value = null
    orders.value = []
    refundReason.value = ''
    payLink.value = ''
    paymentOptions.value = null
    load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button aria-label="返回" class="back" @click="router.push('/vip')">
        <ArrowLeft :size="20" />
      </button>
      <div class="nav-title">{{ orderNo ? '订单详情' : '我的订单' }}</div>
      <button aria-label="会员中心" class="back" @click="router.push('/vip')">
        <ReceiptText :size="18" />
      </button>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取订单中…</div>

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
              {{ STATUS[order.status] || order.status }}
            </span>
          </div>
          <div v-if="order.fulfilled_at" class="row">
            <span class="label">开通时间</span>
            <span>{{ new Date(order.fulfilled_at).toLocaleString() }}</span>
          </div>
          <p v-if="order.product.kind === 'membership'" class="hint">
            会员有效期增加
            {{
              order.product.calendar_months
                ? order.product.calendar_months + ' 个月'
                : order.product.days + ' 天'
            }}，到期不自动续费。
          </p>
          <p v-else-if="order.product.kind === 'token'" class="hint">
            Token 额度 {{ order.product.token_units }}，{{
              order.product.token_valid_days === null
                ? '无固定到期日'
                : '有效期 ' + (order.product.token_valid_days ?? 365) + ' 天'
            }}。
          </p>
        </div>

        <div v-if="canPay" class="card pay-card">
          <div class="pay-title"><Clock3 :size="18" />待支付</div>
          <p v-if="isSandbox" class="hint">
            当前为沙箱模式：点击下面按钮会走真实订单/回调/履约链路，但不会产生真实扣款。
          </p>
          <p v-else-if="onlineProvider" class="hint">
            支付结果以渠道回调确认，未收到回调前订单保持待支付。
          </p>
          <p v-else-if="onlineChannelName" class="hint">{{ onlineChannelName }}暂未开放。</p>
          <p v-else-if="!paymentOptions" class="hint">暂时无法确认支付渠道，订单保持待支付。</p>
          <p v-else class="hint">在线购买尚未开放；订单不会自动扣费，可联系管理员或使用邀请码。</p>
          <button v-if="isSandbox" class="primary" :disabled="busy" @click="sandboxPay">
            {{ busy ? '处理中…' : '沙箱模拟支付' }}
          </button>
          <button v-else-if="onlineProvider" class="primary" :disabled="busy" @click="onlinePay">
            {{ busy ? '创建支付中…' : onlineLabel }}
          </button>
          <p v-if="payLink && onlineProvider" class="hint pay-link">
            若未自动打开，<a :href="payLink" target="_blank" rel="noopener">手动继续支付</a>
          </p>
          <button v-if="!paymentOptions" class="ghost" :disabled="busy" @click="load">
            刷新支付状态
          </button>
          <button
            v-if="order.payment_status === 'pending'"
            class="ghost"
            :disabled="busy"
            @click="cancelOrder"
          >
            取消订单
          </button>
        </div>

        <div v-if="refundSection" class="card pay-card">
          <div class="pay-title"><RotateCcw :size="18" />退款申请</div>
          <template v-if="canRefund">
            <div v-if="order.refunded_cents" class="row">
              <span class="label">已退款</span><span>{{ fmt(order.refunded_cents) }}</span>
            </div>
            <div class="row">
              <span class="label">本次申请金额</span>
              <strong class="amount">{{ fmt(quote.amount_cents) }}</strong>
            </div>
            <p class="hint">
              按原订单实付金额扣除已退款金额计算。退款需审核，会员有效期或 Token 额度可能调整。
            </p>
            <textarea
              v-model="refundReason"
              maxlength="300"
              aria-label="退款原因"
              placeholder="请填写退款原因"
            />
            <button class="ghost" :disabled="busy" @click="requestRefund">提交退款申请</button>
          </template>
          <template v-else>
            <p v-if="quote?.state === 'pending'" class="hint">已有退款申请，请查看下方退款单。</p>
            <p v-else-if="quote?.state === 'review'" class="hint">
              支付或历史退款记录需要核对，请联系管理员。
            </p>
            <p v-else class="hint">暂时无法确认可申请金额，请刷新订单后核对。</p>
            <button class="ghost" :disabled="busy" @click="load">刷新订单</button>
          </template>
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
            <span class="label">状态</span>
            <span>{{
              refund.benefit_reconciliation_pending
                ? '渠道已退款，原权益待核对'
                : REFUND_STATUS[refund.status] || '待核对'
            }}</span>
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
            <div class="order-sub">{{ item.order_no }} · {{ item.created_at?.slice(0, 10) }}</div>
          </div>
          <div class="order-right">
            <div class="amount">{{ fmt(item.amount_cents) }}</div>
            <div class="status" :class="item.status">{{ STATUS[item.status] || item.status }}</div>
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
