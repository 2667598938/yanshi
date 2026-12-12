<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, ClipboardList, ReceiptText } from 'lucide-vue-next'
import { commerceApi } from '../api'

const router = useRouter()
const failed = ref(false)
let generation = 0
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

async function load() {
  const current = ++generation
  loading.value = true
  failed.value = false
  try {
    const result = await commerceApi.manualOrders()
    if (current === generation) orders.value = result
  } catch {
    if (current === generation) failed.value = true
  } finally {
    if (current === generation) loading.value = false
  }
}
onMounted(load)
onBeforeUnmount(() => {
  generation++
})
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.push('/vip')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">人工订单</div>
      <button class="back" @click="router.push('/vip')"><ReceiptText :size="18" /></button>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="failed" class="empty" role="alert">
        <p>暂时无法读取你的人工订单。</p>
        <button class="primary" @click="load">重试</button>
      </div>
      <div v-else-if="!orders.length" class="empty">
        <ClipboardList :size="32" />
        <p>还没有人工订单</p>
        <button class="primary" @click="router.push('/vip')">去会员中心</button>
      </div>
      <div v-else class="order-list">
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="card order-item"
          @click="router.push(`/manual-orders/${item.order_no}`)"
        >
          <div class="oi-head">
            <span class="mono">{{ item.order_no }}</span>
            <em :class="item.status"
              >{{ STATUS[item.status] || item.status
              }}{{ item.discount_review ? ' · 优惠待核' : '' }}</em
            >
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
.page {
  max-width: 760px;
  margin: 0 auto;
  padding: 0 16px 30px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background: var(--bg, #fff);
  border-bottom: 1px solid var(--line, #eee);
}
.back {
  border: none;
  background: transparent;
  color: var(--text, #111);
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.nav-title {
  font-weight: 600;
}
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  color: var(--muted, #777);
  padding: 70px 0;
  text-align: center;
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
  border: 1px solid var(--line, #eee);
  border-radius: 14px;
  padding: 14px;
  background: var(--card, #fff);
  cursor: pointer;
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
  color: var(--muted, #666);
}
.oi-head em {
  font-style: normal;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f3f4f6;
  color: #4b5563;
}
.oi-head em.fulfilled {
  background: #ecfdf5;
  color: #047857;
}
.oi-head em.awaiting_review,
.oi-head em.confirmed {
  background: #fffbeb;
  color: #b45309;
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
  color: var(--muted, #666);
}
.oi-foot span:first-child {
  color: var(--text, #111);
  font-weight: 600;
}
.primary {
  border: none;
  border-radius: 10px;
  padding: 9px 16px;
  background: var(--accent, #7c3aed);
  color: #fff;
  cursor: pointer;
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
.ub-r2 .order-item {
  border: 1px solid var(--line);
  border-radius: 15px;
  transition: border-color 0.2s;
}
.ub-r2 :is(.oi-head, .oi-foot) {
  flex-wrap: wrap;
  gap: 8px;
}
.ub-r2 :is(.oi-title, .mono) {
  overflow-wrap: anywhere;
}
.ub-r2 .mono {
  font-variant-numeric: tabular-nums;
}
.ub-r2 .primary {
  min-height: 44px;
}
@media (hover: hover) {
  .ub-r2 .order-item:hover {
    border-color: var(--primary);
  }
}
</style>
