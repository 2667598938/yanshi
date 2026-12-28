<script setup>
import { onMounted, computed } from 'vue'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useClockStore } from '../../../shared/stores/clock'
import { diffDayKeys } from '../../../shared/utils/date'

const props = defineProps({ primaryExamDate: { type: String, default: '' } })
const nodes = useTimeNodesStore()
const clock = useClockStore()
const primaryExamNames = new Set(['考研初试', '初试'])
onMounted(() => nodes.load().catch(() => {}))

const shown = computed(() =>
  nodes.list
    .filter(
      ({ id, value, _rev }) =>
        value.show_on_home &&
        !(
          Number(_rev) === 1 &&
          (id === 'time-node-exam' || (!props.primaryExamDate && id === 'time-node-score'))
        ) &&
        !(
          value.target_date === props.primaryExamDate &&
          primaryExamNames.has(value.node_name.trim())
        ),
    )
    .sort((a, b) => a.value.target_date.localeCompare(b.value.target_date))
    .map((row) => ({ ...row, days: diffDayKeys(clock.today, row.value.target_date) })),
)
</script>
<template>
  <section v-if="shown.length" class="time-nodes" aria-label="时间节点">
    <header>
      <h2>时间节点</h2>
      <router-link to="/settings/time-nodes">管理</router-link>
    </header>
    <div class="node-list">
      <article v-for="row in shown" :key="row.id" class="time-node">
        <h3>{{ row.value.node_name }}</h3>
        <time :datetime="row.value.target_date">{{ row.value.target_date }}</time>
        <strong>{{ row.days < 0 ? '已过去' : '还有' }} {{ Math.abs(row.days) }} 天</strong>
        <p v-if="row.value.custom_msg">{{ row.value.custom_msg }}</p>
      </article>
    </div>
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
</style>
