<script>
// 仅记住上次显示的内置短句编号，不保存账号或寄语。
const messages = [
  '先选一件今天能做完的小事。',
  '把最容易忘的一点再写一遍。',
  '给难题留点时间，也给自己留点休息。',
  '合上书，试着讲一遍刚学的内容。',
  '翻翻上次的错题，看看哪里有了进步。',
  '今天的计划里，也可以留一点空白。',
]
let previous = -1
function pickStart() {
  const count = messages.length
  previous =
    previous < 0
      ? Math.floor(Math.random() * count)
      : (previous + 1 + Math.floor(Math.random() * (count - 1))) % count
  return previous
}
</script>

<script setup>
import { onMounted, computed } from 'vue'
import { useAuthStore } from '../stores/auth'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useClockStore } from '../stores/clock'
import { diffDayKeys } from '../utils/date'

const props = defineProps({ primaryExamDate: { type: String, default: '' } })
const auth = useAuthStore()
const motto = computed(() => auth.user?.custom_motto?.trim())
const start = pickStart()
const nodes = useTimeNodesStore()
const clock = useClockStore()
onMounted(() => nodes.load().catch(() => {}))

function estimatedScore({ id, value, _rev }) {
  return (
    id === 'time-node-score' && _rev === 1 && value.node_name === '初试出分' && !value.custom_msg
  )
}

function visibleOnHome(row) {
  const { id, value, _rev } = row
  if (!value.show_on_home) return false
  // Only hide untouched system defaults. Personal reminders can share the exam name and date.
  if (estimatedScore(row)) {
    if (!props.primaryExamDate) return false
    const examYear = Number(props.primaryExamDate.slice(0, 4))
    return Number(value.target_date.slice(0, 4)) === examYear + 1
  }
  return !(
    id === 'time-node-exam' &&
    _rev === 1 &&
    value.node_name === '考研初试' &&
    !value.custom_msg
  )
}

const shown = computed(() =>
  nodes.list
    .filter(visibleOnHome)
    .sort((a, b) => a.value.target_date.localeCompare(b.value.target_date))
    .map((row) => ({ ...row, days: diffDayKeys(clock.today, row.value.target_date) })),
)
</script>
<template>
  <section v-if="shown.length || motto" class="time-nodes" aria-label="时间节点">
    <header>
      <h2>时间节点</h2>
      <router-link to="/settings/time-nodes">管理</router-link>
    </header>
    <div v-if="shown.length" class="node-list">
      <article v-for="(row, index) in shown" :key="row.id" class="time-node">
        <h3>{{ row.value.node_name }}{{ estimatedScore(row) ? '（预计）' : '' }}</h3>
        <time :datetime="row.value.target_date">{{ row.value.target_date }}</time>
        <strong>{{ row.days < 0 ? '已过去' : '还有' }} {{ Math.abs(row.days) }} 天</strong>
        <p>{{ row.value.custom_msg?.trim() || messages[(start + index) % messages.length] }}</p>
      </article>
    </div>
    <p v-if="motto" class="personal-motto">{{ motto }}</p>
  </section>
</template>
<style scoped>
.time-nodes {
  padding: 12px;
  background: var(--glass);
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 20px;
  box-shadow: var(--shadow);
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
}
header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
h2,
h3 {
  margin: 0;
  font-size: 14px;
  line-height: 1.35;
}
a {
  color: var(--primary-deep);
  font-size: 13px;
}
.node-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 130px), 1fr));
  gap: 8px;
}
.time-node {
  display: grid;
  gap: 2px;
  padding: 9px 10px;
  background: var(--card, #fff);
  border-radius: 10px;
  overflow-wrap: anywhere;
}
strong {
  color: var(--primary-deep);
  font-size: 14px;
}
time,
p {
  color: var(--sub);
  font-size: 12px;
  line-height: 1.5;
}
p {
  margin: 2px 0 0;
  white-space: pre-wrap;
}
.personal-motto {
  margin-top: 12px;
  font-size: 14px;
  line-height: 1.7;
  color: inherit;
  overflow-wrap: anywhere;
}
</style>
