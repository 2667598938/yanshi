<script setup>
import { computed, onMounted, ref } from 'vue'
import { http } from '../../../platform/http/client'
import { useToast } from '../../../shared/composables/useToast'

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
  <div class="page overview-board">
    <header class="ov-head">
      <div>
        <span class="ov-eyebrow">BOARD OVERVIEW</span>
        <h1>全功能总览板</h1>
      </div>
      <span v-if="overview" class="ov-date">{{ overview.date }}</span>
    </header>
    <p v-if="loading" class="empty">总览加载中…</p>
    <p v-else-if="!overview" class="empty">总览加载失败，请稍后重试。</p>
    <div v-else class="ov-grid">
      <router-link v-for="card in cards" :key="card.key" class="card ov-card" :to="card.to">
        <span class="ov-label">{{ card.label }}</span>
        <strong class="tnum">{{ card.value }}</strong>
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
  color: var(--faint);
}
.ov-head h1 {
  font-size: 20px;
  line-height: 28px;
  margin: 4px 0;
}
.ov-date {
  font-size: 13px;
  color: var(--sub);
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
  background: var(--glass);
}
.ov-card:nth-child(1) {
  background:
    linear-gradient(135deg, rgba(79, 70, 229, 0.08), rgba(139, 92, 246, 0.08)), var(--glass);
}
.ov-label {
  font-size: 13px;
  color: var(--sub);
  font-weight: 600;
}
.ov-card strong {
  font-size: 26px;
  line-height: 32px;
  color: var(--primary);
}
.ov-card small {
  font-size: 12px;
  color: var(--faint);
}
.empty {
  font-size: 14px;
  color: var(--sub);
}
</style>
