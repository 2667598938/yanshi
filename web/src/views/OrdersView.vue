<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, CheckCircle2, Clock3, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { commerceApi } from '../api'
import { useToast } from '../composables/useToast'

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
  () => order.value && order.value.payment_status !== 'paid' && order.value.status === 'pending',
)
const canRefund = computed(
  () => order.value && ['paid', 'fulfilled', 'partially_refunded'].includes(order.value.status),
)

const STATUS = {
  pending: '待支付',
  paid: '已支付',
  fulfilled: '已开通',
  closed: '已关闭',
  refunded: '已退款',
  partially_refunded: '部分退款',
}

async function load() {
  loading.value = true
  try {
    if (orderNo.value) {
      const [availability, selected] = await Promise.all([
        commerceApi.products().catch(() => null),
        commerceApi.order(orderNo.value),
      ])
      paymentOptions.value = availability
      order.value = selected
    } else {
      orders.value = await commerceApi.orders()
    }
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function sandboxPay() {
  if (busy.value || !isSandbox.value || !canPay.value) return
  busy.value = true
  try {
    await commerceApi.pay(order.value.order_no, 'sandbox')
    order.value = await commerceApi.sandboxPay(order.value.order_no)
    toast('沙箱支付成功，订单已履约')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function onlinePay() {
  if (busy.value || !onlineProvider.value || !canPay.value) return
  busy.value = true
  try {
    const result = await commerceApi.pay(order.value.order_no, onlineProvider.value)
    payLink.value = result.payment_url
    if (result.payment_url.startsWith('http')) window.location.href = result.payment_url
    else window.open(result.payment_url, '_blank', 'noopener')
    toast('支付请求已创建，请完成支付后等待回调确认')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function cancelOrder() {
  if (busy.value) return
  busy.value = true
  try {
    order.value = await commerceApi.cancelOrder(order.value.order_no)
    toast('订单已取消，折扣券已释放')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function requestRefund() {
  if (busy.value) return
  const reason = refundReason.value.trim()
  if (reason.length < 2) {
    toast('请填写退款原因')
    return
  }
  busy.value = true
  try {
    const result = await commerceApi.refund(order.value.order_no, reason)
    toast(`退款申请已提交：${result.refund_no}`)
    refundReason.value = ''
    order.value = await commerceApi.order(order.value.order_no)
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

onMounted(load)
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.push('/vip')"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">{{ orderNo ? '订单详情' : '我的订单' }}</div>
      <button class="ub-icon-btn" @click="router.push('/vip')"><ReceiptText :size="18" /></button>
    </div>

    <div class="c-body ub-arrive">
      <div v-if="loading" class="ub-empty">读取订单中…</div>

      <template v-else-if="order">
        <div class="ub-card order-card">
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
            <span class="ub-tag status" :class="order.status">
              {{ STATUS[order.status] || order.status }}
            </span>
          </div>
          <div v-if="order.fulfilled_at" class="row">
            <span class="label">开通时间</span>
            <span>{{ new Date(order.fulfilled_at).toLocaleString() }}</span>
          </div>
          <p v-if="order.product.kind === 'membership'" class="hint">
            会员有效期增加 {{ order.product.days }} 天；到期不自动续费。
          </p>
          <p v-else-if="order.product.kind === 'token'" class="hint">
            Token 额度 {{ order.product.token_units }}，有效期
            {{ order.product.token_valid_days }} 天。
          </p>
        </div>

        <div v-if="canPay" class="ub-card pay-card">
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
          <button
            v-if="isSandbox"
            class="ub-btn ub-btn--primary-grad ub-btn--block"
            :disabled="busy"
            @click="sandboxPay"
          >
            {{ busy ? '处理中…' : '沙箱模拟支付' }}
          </button>
          <button
            v-else-if="onlineProvider"
            class="ub-btn ub-btn--primary-grad ub-btn--block"
            :disabled="busy"
            @click="onlinePay"
          >
            {{ busy ? '创建支付中…' : onlineLabel }}
          </button>
          <p v-if="payLink && onlineProvider" class="hint pay-link">
            若未自动打开，<a :href="payLink" target="_blank" rel="noopener">手动继续支付</a>
          </p>
          <button
            v-if="!paymentOptions"
            class="ub-btn ub-btn--secondary ub-btn--block"
            :disabled="busy"
            @click="load"
          >
            刷新支付状态
          </button>
          <button
            v-if="order.payment_status === 'pending'"
            class="ub-btn ub-btn--secondary ub-btn--block"
            :disabled="busy"
            @click="cancelOrder"
          >
            取消订单
          </button>
        </div>

        <div v-if="canRefund" class="ub-card pay-card">
          <div class="pay-title"><RotateCcw :size="18" />申请退款</div>
          <p class="hint">退款需管理员审核；Token 已使用或会员权益已消费时可能转人工处理。</p>
          <textarea
            v-model="refundReason"
            class="ub-textarea"
            maxlength="300"
            placeholder="请填写退款原因"
          />
          <button
            class="ub-btn ub-btn--secondary ub-btn--block"
            :disabled="busy"
            @click="requestRefund"
          >
            提交退款申请
          </button>
        </div>

        <div
          v-for="refund in order.refunds || []"
          :key="refund.refund_no"
          class="ub-card refund-item"
        >
          <div class="row">
            <span class="label">退款单</span>
            <span class="mono">{{ refund.refund_no }}</span>
          </div>
          <div class="row">
            <span class="label">金额</span><span>{{ fmt(refund.amount_cents) }}</span>
          </div>
          <div class="row">
            <span class="label">状态</span><span>{{ refund.status }}</span>
          </div>
        </div>
      </template>

      <template v-else>
        <div v-if="!orders.length" class="ub-empty">
          <CheckCircle2 :size="34" />
          <p>还没有订单。会员与 Token 商品会在开放购买后显示在这里。</p>
        </div>
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="ub-card ub-card--interactive order-row"
          @click="router.push(`/orders/${item.order_no}`)"
        >
          <div>
            <div class="order-title">{{ item.product.title }}</div>
            <div class="order-sub">{{ item.order_no }} · {{ item.created_at?.slice(0, 10) }}</div>
          </div>
          <div class="order-right">
            <div class="amount">{{ fmt(item.amount_cents) }}</div>
            <div class="ub-tag status" :class="item.status">
              {{ STATUS[item.status] || item.status }}
            </div>
          </div>
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.c-nav-title {
  flex: 1;
  font-size: 17px;
  font-weight: 800;
}
.c-body {
  display: grid;
  gap: 14px;
}

.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 0;
  font-size: 14px;
  border-bottom: 1px solid var(--ub-hairline);
}
.row:last-child {
  border-bottom: none;
}
.label {
  color: var(--ub-faint);
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  word-break: break-all;
}
.amount {
  font-weight: 800;
  color: var(--ub-warning);
}
.status {
  font-weight: 700;
  font-size: 13px;
}
.status.fulfilled,
.status.paid {
  color: var(--ub-success);
}
.status.pending {
  color: var(--ub-warning);
}
.status.refunded,
.status.partially_refunded {
  color: var(--ub-sub);
}
.hint {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ub-faint);
}
.c-body .ub-btn--primary-grad,
.c-body .ub-textarea {
  margin-top: 10px;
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
  color: var(--ub-faint);
}
.order-right {
  text-align: right;
  display: grid;
  gap: 4px;
}

/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 860px;
  margin-inline: auto;
}

.row {
  border-bottom-color: var(--ub-hairline);
  color: var(--ub-ink);
  font-size: 15px;
}
.label {
  color: var(--ub-sub);
}
.mono {
  color: var(--ub-sub);
  font-variant-numeric: tabular-nums;
}
.amount {
  color: var(--ub-ink);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.status.fulfilled,
.status.paid {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.status.pending {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.status.refunded,
.status.partially_refunded {
  background: var(--ub-field-soft);
  color: var(--ub-sub);
}
.hint {
  color: var(--ub-faint);
  font-size: 13px;
}
.hint a {
  color: var(--ub-link);
}
.pay-title {
  font-size: 16px;
  font-weight: 650;
  color: var(--ub-ink);
}
.order-row {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  text-align: left;
  cursor: pointer;
  font: inherit;
}
.order-title {
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.order-sub {
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
</style>
