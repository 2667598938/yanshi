<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  ArrowUpRight,
  CheckSquare,
  Clock,
  BookOpen,
  Star,
  CalendarCheck2,
  Files,
  Pencil,
} from 'lucide-vue-next'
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
const icons = {
  tasks: CheckSquare,
  focus: Clock,
  mistakes: BookOpen,
  stars: Star,
  streak: CalendarCheck2,
  papers: Files,
  cloze: Pencil,
}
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
        <router-link to="/" class="ov-eyebrow">返回今日</router-link>
        <h1>全功能总览板</h1>
      </div>
      <span v-if="overview" class="ov-date">{{ overview.date }}</span>
    </header>
    <p v-if="loading" class="empty">总览加载中…</p>
    <p v-else-if="!overview" class="empty">总览加载失败，请稍后重试。</p>
    <div v-else class="ov-grid">
      <router-link
        v-for="card in cards"
        :key="card.key"
        class="card ov-card"
        :data-item="card.key"
        :to="card.to"
      >
        <span class="ov-label"
          ><component :is="icons[card.key]" :size="18" />{{ card.label }}<ArrowUpRight :size="16"
        /></span>
        <strong class="tnum">{{ card.value }}</strong>
        <small>{{ card.hint }}</small>
      </router-link>
    </div>
  </div>
</template>
<style scoped>
.overview-board.page {
  display: grid;
  gap: 26px;
  max-width: 1210px;
  margin: auto;
  padding: clamp(22px, 4vw, 48px) var(--gutter);
}
.ov-head,
.ov-label {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ov-head {
  justify-content: space-between;
  align-items: flex-end;
  flex-wrap: wrap;
}
.ov-eyebrow {
  font-size: 13px;
  color: var(--primary);
  text-decoration: none;
}
.ov-head h1 {
  font-size: clamp(23px, 3vw, 34px);
  margin-top: 6px;
  line-height: 1.25;
}
.ov-date,
.empty {
  font-size: 14px;
  color: var(--sub);
}
.ov-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.ov-grid .ov-card {
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: 6px;
  padding: clamp(14px, 2vw, 28px);
  margin: 0;
  border-radius: 20px;
  text-decoration: none;
  color: var(--ink);
  background: var(--card);
  border: 1px solid var(--line);
  box-shadow: none;
}
.ov-card[data-item='focus'] {
  background: var(--primary);
  color: white;
}
.ov-card[data-item='tasks'] {
  background: var(--mint);
  color: var(--pine);
}
.ov-card[data-item='stars'] {
  background: #ffedbe;
  color: #624018;
}
.ov-label {
  font-size: 14px;
  font-weight: 650;
  gap: 6px;
}
.ov-label svg:last-child {
  margin-left: auto;
}
.ov-card strong {
  align-self: end;
  font-size: clamp(21px, 2.2vw, 30px);
  letter-spacing: -0.03em;
  margin-top: 18px;
}
.ov-card small {
  font-size: 12px;
  opacity: 0.78;
}
.ov-card:last-child {
  grid-column: 1/-1;
}
@media (min-width: 760px) {
  .ov-grid {
    gap: 20px;
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
  .ov-card:nth-child(n) {
    grid-column: span 2;
  }
  .ov-card:nth-child(-n + 2) {
    grid-column: span 3;
  }
  .ov-card:nth-child(n + 6) {
    grid-column: span 3;
  }
  .ov-card:nth-child(-n + 2) strong {
    font-size: 42px;
  }
}
@media (hover: hover) {
  .ov-grid .ov-card:hover {
    border-color: var(--primary);
    box-shadow: 0 8px 24px #00230f12;
  }
}
@media (max-width: 360px) {
  .ov-label svg:last-child {
    display: none;
  }
}
</style>
