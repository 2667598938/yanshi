<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, ClipboardList, ReceiptText } from 'lucide-vue-next'
import { commerceApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const orders = ref([])

const STATUS = {
  awaiting_contact: '待联系',
  awaiting_payment: '待付款',
  awaiting_review: '待审核',
  confirmed: '已确认收款',
  fulfilled: '已履约',
  rejected: '审核驳回',
  cancelled: '已取消',
  closed: '已关闭',
  refunding: '退款处理中',
  refunded: '已退款',
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

onMounted(async () => {
  try {
    orders.value = await commerceApi.manualOrders()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.push('/vip')"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">人工订单</div>
      <button class="ub-icon-btn" @click="router.push('/vip')"><ReceiptText :size="18" /></button>
    </div>

    <div class="c-body ub-arrive">
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!orders.length" class="ub-empty">
        <ClipboardList :size="32" />
        <p>还没有人工订单</p>
        <button class="ub-btn ub-btn--primary-grad" @click="router.push('/vip')">去会员中心</button>
      </div>
      <div v-else class="order-list">
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="ub-card order-item"
          @click="router.push(`/manual-orders/${item.order_no}`)"
        >
          <div class="oi-head">
            <span class="mono">{{ item.order_no }}</span>
            <em class="ub-tag" :class="item.status">{{ STATUS[item.status] || item.status }}</em>
          </div>
          <div class="oi-title">{{ item.product.title }}</div>
          <div class="oi-foot">
            <span>{{ fmt(item.amount_cents) }}</span>
            <span>{{ new Date(item.created_at).toLocaleDateString() }}</span>
            <ChevronRight :size="16" />
          </div>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.c-nav {
  position: sticky;
  top: 0;
  z-index: 5;
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-hairline);
  padding-block: 10px;
}

.c-nav-title {
  font-weight: 600;
}
.ub-empty p {
  margin: 0;
  color: var(--ub-sub);
}
.order-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-top: 16px;
}
.order-item {
  width: 100%;
  text-align: left;
  cursor: pointer;
  font: inherit;
  padding: 18px;
  border-radius: 16px;
}
.oi-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: var(--ub-sub);
}

.oi-head em.fulfilled {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.oi-head em.awaiting_review,
.oi-head em.confirmed {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.oi-title {
  margin: 8px 0;
  font-size: 15px;
  font-weight: 600;
}
.oi-foot {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: var(--ub-sub);
}
.oi-foot span:first-child {
  color: var(--ub-ink);
  font-weight: 600;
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
  max-width: 760px;
  margin-inline: auto;
}

.order-list {
  padding-top: 0;
  gap: 12px;
}
.mono {
  color: var(--ub-sub);
  font-variant-numeric: tabular-nums;
}
.oi-head em.fulfilled {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.oi-head em.awaiting_review,
.oi-head em.confirmed {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.oi-title {
  color: var(--ub-ink);
  font-size: 15px;
  font-weight: 650;
}
.oi-foot {
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
.oi-foot span:first-child {
  color: var(--ub-ink);
  font-weight: 650;
}

.c-nav {
  justify-content: space-between;
}
</style>
