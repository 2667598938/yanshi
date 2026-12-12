<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Bell,
  BookOpen,
  ChevronRight,
  ClipboardList,
  LifeBuoy,
  Megaphone,
  RefreshCw,
  Wallet,
} from 'lucide-vue-next'
import PendingPostReports from '../components/PendingPostReports.vue'
import { adminCockpitApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const data = ref(null)
const reportsOpen = ref(false)
const loading = ref(true)

const STATUS = {
  awaiting_contact: '待联系',
  awaiting_payment: '待付款',
  awaiting_review: '待审核',
  confirmed: '已确认',
  fulfilled: '已履约',
  rejected: '已驳回',
  cancelled: '已取消',
  closed: '已关闭',
  refunding: '退款中',
  refunded: '已退款',
  pending: '待审核',
  granted: '已发放',
  revoked: '已撤销',
  open: '待处理',
  processing: '处理中',
  waiting_user: '等待补充',
  published: '已发布',
}
function detail(item) {
  return STATUS[item.detail] || item.detail
}
const manualTotal = computed(() => {
  const m = data.value?.queues?.manual
  return m ? m.awaiting_contact + m.awaiting_payment + m.awaiting_review : 0
})
const supportTotal = computed(() => {
  const s = data.value?.queues?.support
  return s ? s.open + s.processing + s.waiting_user : 0
})
const supportTiming = computed(() => {
  const s = data.value?.queues?.support
  if (!s) return ''
  const parts = []
  if (s.unresponded) parts.push(`${s.unresponded} 单未响应`)
  if (s.first_response_avg_minutes != null) {
    parts.push(`平均首响 ${duration(s.first_response_avg_minutes)}`)
  }
  if (s.resolution_avg_minutes != null) {
    parts.push(`平均解决 ${duration(s.resolution_avg_minutes)}`)
  }
  return parts.join(' · ')
})
const supportRating = computed(() => {
  const s = data.value?.queues?.support
  if (!s?.rating_count) return '暂无评价'
  return `满意度 ${Number(s.rating_avg).toFixed(1)} · ${s.rating_count} 人评价${
    s.low_ratings ? ` · ${s.low_ratings} 个低分` : ''
  }`
})
function money(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}
function duration(minutes) {
  const value = Number(minutes || 0)
  if (value < 60) return `${Math.round(value)} 分钟`
  if (value < 1440) return `${(value / 60).toFixed(1)} 小时`
  return `${(value / 1440).toFixed(1)} 天`
}
function wait(minutes) {
  if (!minutes) return '暂无等待'
  if (minutes < 60) return `最久 ${minutes} 分钟`
  if (minutes < 1440) return `最久 ${Math.floor(minutes / 60)} 小时`
  return `最久 ${Math.floor(minutes / 1440)} 天`
}
function fmt(value) {
  return value ? new Date(value).toLocaleString() : ''
}
async function load() {
  loading.value = true
  try {
    data.value = await adminCockpitApi.get()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="icon" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">运营驾驶舱</div>
      <button class="icon" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div class="intro">
        <h1>今天先处理什么</h1>
        <p>待办、收入与近期业务事件都来自真实业务表；这里只汇总，不替代各模块的审核动作。</p>
      </div>
      <div v-if="loading" class="empty">读取中…</div>
      <template v-else-if="data">
        <section class="queues">
          <button
            v-if="data.queues.post_reports != null"
            class="queue"
            :aria-expanded="reportsOpen"
            @click="reportsOpen = !reportsOpen"
          >
            <ClipboardList :size="20" />
            <div>
              <strong>{{ data.queues.post_reports }}</strong><span>动态举报待审</span>
            </div>
          </button>
          <button class="queue urgent" @click="router.push('/admin/manual-orders')">
            <Wallet :size="20" />
            <div>
              <strong>{{ manualTotal }}</strong><span
                >人工订单待处理 · {{ wait(data.queues.manual.oldest_minutes) }}</span
              >
            </div>
            <ChevronRight :size="18" />
          </button>
          <button
            class="queue"
            @click="router.push({ path: '/admin/support', query: { status: 'unfinished' } })"
          >
            <LifeBuoy :size="20" />
            <div>
              <strong>{{ supportTotal }}</strong><span
                >客服工单未结束 · {{ data.queues.support.unassigned }} 个未分配 · {{ supportRating
                }}<template v-if="supportTiming"> · {{ supportTiming }}</template></span
              >
            </div>
            <ChevronRight :size="18" />
          </button>
          <button class="queue" @click="router.push('/admin/marketing')">
            <Megaphone :size="20" />
            <div>
              <strong>{{ data.queues.marketing.pending_claims }}</strong><span
                >活动奖励待审 · {{ data.queues.marketing.active_campaigns }} 个进行中活动</span
              >
            </div>
            <ChevronRight :size="18" />
          </button>
          <button class="queue" @click="router.push('/admin/notices')">
            <Bell :size="20" />
            <div>
              <strong>{{ data.queues.notices.draft }}</strong><span
                >公告草稿 · {{ data.queues.notices.published }} 条已发布</span
              >
            </div>
            <ChevronRight :size="18" />
          </button>
          <button class="queue" @click="router.push('/admin/help?queue=drafts')">
            <BookOpen :size="20" />
            <div>
              <strong>{{ data.queues.help.draft }}</strong><span
                >帮助文章草稿 · 共 {{ data.queues.help.articles }} 篇</span
              >
            </div>
            <ChevronRight :size="18" />
          </button>
          <button class="queue" @click="router.push('/admin/help?queue=feedback-open')">
            <BookOpen :size="20" />
            <div>
              <strong>{{ data.queues.help.feedback_open }}</strong><span>帮助中心待处理反馈</span>
            </div>
            <ChevronRight :size="18" />
          </button>
        </section>

        <PendingPostReports v-if="data.queues.post_reports != null && reportsOpen" />
        <section class="money card">
          <div class="card-head">
            <Wallet :size="18" /><strong>人工实收</strong><span>不含赠送与在线支付</span>
          </div>
          <div class="money-grid">
            <div>
              <b>{{ money(data.commerce.manual_received_today_cents) }}</b><span>今日到账</span>
            </div>
            <div>
              <b>{{ money(data.commerce.manual_received_30d_cents) }}</b><span>近 30 天到账</span>
            </div>
            <div>
              <b>{{ money(data.commerce.manual_refund_30d_cents) }}</b><span>近 30 天退款</span>
            </div>
          </div>
          <p class="fine">数字来自人工交易流水 cash 科目；真实微信/支付宝仍未接入。</p>
        </section>

        <section class="card">
          <div class="card-head"><ClipboardList :size="18" /><strong>近期业务动态</strong></div>
          <div v-if="!data.activity.length" class="empty small">还没有业务事件</div>
          <button
            v-for="item in data.activity"
            :key="item.kind + item.at + item.title"
            class="event"
            @click="router.push(item.link)"
          >
            <span class="dot" :class="item.kind" />
            <div class="event-body">
              <strong>{{ item.title }}</strong><span>{{ detail(item) }}</span>
            </div>
            <span class="time">{{ fmt(item.at) }}</span>
          </button>
        </section>
      </template>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
  margin: 0 auto;
  padding: 14px 18px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--bg, #f7f8f6);
}
.nav-title {
  flex: 1;
  text-align: center;
  font-weight: 700;
}
.icon {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: inherit;
}
.intro {
  margin: 12px 0 18px;
}
.intro h1 {
  margin: 0 0 5px;
  font-size: 22px;
}
.intro p {
  margin: 0;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.6;
}
.queues {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}
.queue {
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 12px;
  background: var(--card, #fff);
  padding: 14px;
  text-align: left;
  color: inherit;
  cursor: pointer;
}
.queue.urgent {
  border-color: rgba(176, 108, 48, 0.35);
  background: rgba(176, 108, 48, 0.05);
}
.queue div {
  flex: 1;
  display: grid;
  gap: 3px;
  min-width: 0;
}
.queue strong {
  font-size: 22px;
}
.queue span {
  color: var(--muted, #6b7280);
  font-size: 12px;
  line-height: 1.45;
}
.card {
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  background: var(--card, #fff);
  padding: 16px;
  margin-bottom: 14px;
}
.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.card-head span {
  color: var(--muted, #6b7280);
  font-size: 12px;
  margin-left: auto;
}
.money-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 10px;
}
.money-grid div {
  background: #f6f8f2;
  border-radius: 12px;
  padding: 12px;
}
.money-grid b {
  display: block;
  font-size: 20px;
}
.money-grid span {
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.event {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  border: 0;
  border-top: 1px solid var(--line, #e6e8e2);
  background: none;
  padding: 11px 0;
  text-align: left;
  color: inherit;
  cursor: pointer;
}
.event:first-of-type {
  border-top: 0;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #2f6b4f;
  flex: none;
}
.dot.support {
  background: #b06c30;
}
.dot.notice {
  background: #3f5f8f;
}
.dot.marketing {
  background: #7a5b96;
}
.event-body {
  flex: 1;
  display: grid;
  gap: 3px;
  min-width: 0;
}
.event-body strong {
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.event-body span {
  color: var(--muted, #6b7280);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.time {
  color: #9ca3af;
  font-size: 11px;
  white-space: nowrap;
}
.empty {
  padding: 34px;
  text-align: center;
  color: var(--muted, #6b7280);
}
.empty.small {
  padding: 18px;
}
.fine {
  color: var(--muted, #6b7280);
  font-size: 12px;
  line-height: 1.5;
  margin: 12px 0 0;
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
.ub-studio :is(.form, .field-group, .grid, .grid2) > * {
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
.ub-studio .queues {
  gap: 10px;
}
.ub-studio .queue {
  border-radius: 14px;
  border: 1px solid var(--line);
  transition: border-color 0.18s;
}
.ub-studio .queue.urgent {
  border-inline-start: 3px solid #d15c67;
}
.ub-studio .money-grid {
  gap: 10px;
}
.ub-studio .money {
  font-variant-numeric: tabular-nums;
}
.ub-studio .event {
  gap: 10px;
  padding-block: 12px;
}
.ub-studio .event-body {
  min-width: 0;
  overflow-wrap: anywhere;
}
.ub-studio .time {
  font-variant-numeric: tabular-nums;
}
</style>
