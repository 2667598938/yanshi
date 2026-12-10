<script setup>
import { computed, onMounted, ref } from 'vue'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'

const { toast } = useToast()
const overview = ref(null)
const loading = ref(true)

onMounted(async () => {
  try {
    overview.value = await http.get('/v3/overview')
  } catch (e) {
    toast(e.message || '总览加载失败')
  } finally {
    loading.value = false
  }
})

// 每卡链到对应页面。
const cards = computed(() => {
  const o = overview.value
  if (!o) return []
  return [
    {
      key: 'tasks',
      to: '/tasks',
      label: '今日任务',
      value: `${o.tasks_done}/${o.tasks_total}`,
      hint: '已完成 / 今日共计',
    },
    {
      key: 'focus',
      to: '/focus',
      label: '今日专注',
      value: `${o.focus_minutes_today} 分钟`,
      hint: '今日专注时长',
    },
    {
      key: 'mistakes',
      to: '/mistakes',
      label: '错题本',
      value: `${o.mistakes} 道`,
      hint: '累计错题',
    },
    { key: 'stars', to: '/rewards', label: '星光余额', value: `${o.stars}`, hint: '星光奖励商店' },
    {
      key: 'streak',
      to: '/',
      label: '连续签到',
      value: `${o.streak} 天`,
      hint: '打卡 / 专注 / 请假均有效',
    },
    {
      key: 'papers',
      to: '/papers',
      label: '真题套卷',
      value: `${o.papers} 条得分`,
      hint: '历年真题套卷矩阵',
    },
    {
      key: 'cloze',
      to: '/cloze',
      label: '挖空背诵卡',
      value: `${o.cloze_cards} 张`,
      hint: '挖空背诵卡片',
    },
  ]
})
</script>
<template>
  <div class="ub-page ub-page--narrow ub-arrive overview-board">
    <header class="ov-head">
      <div>
        <span class="ov-eyebrow">BOARD OVERVIEW</span>
        <h1 class="ub-title">全功能总览板</h1>
      </div>
      <span v-if="overview" class="ov-date">{{ overview.date }}</span>
    </header>
    <p v-if="loading" class="ub-empty"><span class="ub-spinner" aria-hidden="true"></span>总览加载中…</p>
    <p v-else-if="!overview" class="ub-empty">总览加载失败，请稍后重试。</p>
    <div v-else class="ov-grid">
      <router-link v-for="card in cards" :key="card.key" class="ub-card ov-card" :to="card.to">
        <span class="ov-label">{{ card.label }}</span>
        <strong class="ub-num">{{ card.value }}</strong>
        <small>{{ card.hint }}</small>
      </router-link>
    </div>
  </div>
</template>
<style scoped>
.overview-board {
  display: grid;
  gap: 12px;
  width: 100%;
  max-width: 1160px;
  margin: 0 auto;
}
.ov-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}
.ov-eyebrow {
  display: block;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 1.5px;
  color: var(--ub-faint);
}
.ov-head h1 {
  font-size: 20px;
  line-height: 28px;
  margin: 4px 0;
}
.ov-date {
  font-size: 13px;
  color: var(--ub-sub);
}
.ov-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
@media (min-width: 960px) {
  .overview-board {
    padding: 24px 28px 36px;
    gap: 16px;
  }
  .ov-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
  }
}
.ov-card {
  display: grid;
  gap: 4px;
  padding: 16px !important;
  margin: 0 !important;
  border-radius: 20px;
  text-decoration: none;
  color: inherit;
  background: var(--ub-surface);
}
.ov-card:nth-child(1) {
  background:
    linear-gradient(135deg, var(--ub-blue-soft), var(--ub-blue-soft)), var(--ub-surface);
}
.ov-label {
  font-size: 13px;
  color: var(--ub-sub);
  font-weight: 600;
}
.ov-card strong {
  font-size: 26px;
  line-height: 32px;
  color: var(--ub-blue);
}
.ov-card small {
  font-size: 12px;
  color: var(--ub-faint);
}
.ub-empty {
  font-size: 14px;
  color: var(--ub-sub);
}
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.ov-head .ub-title {
  font-size: var(--ub-text-display);
}
.ov-card {
  margin: 0;
}
a.ov-card:focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
</style>
