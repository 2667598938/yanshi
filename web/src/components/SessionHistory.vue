<script setup>
import { computed } from 'vue'
import { fmtClock } from '../utils/date'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  subjects: { type: Object, default: () => ({}) },
  tasks: { type: Array, default: () => [] },
})
const records = computed(() => [...props.rows].sort((a, b) =>
  (Number(b.startedAt) || 0) - (Number(a.startedAt) || 0) || String(a.id).localeCompare(String(b.id))))
const taskNames = computed(() => new Map(props.tasks.map(task => [task.id, task.title])))
function timestamp(value) {
  if (!Number.isFinite(value) || value <= 0) return '时间未知'
  const date = new Date(value + 8 * 3600000)
  return Number.isFinite(date.getTime()) ? date.toISOString().slice(0, 16).replace('T', ' ') : '时间未知'
}
function duration(value) {
  return Number.isFinite(value) && value >= 0 ? fmtClock(value) : '时长未知'
}
</script>

<template>
  <details v-if="records.length" class="session-history" open>
    <summary>专注记录 · {{ records.length }} 条</summary>
    <p class="history-hint">北京时间 · 有效专注时长已扣除暂停</p>
    <ol>
      <li v-for="record in records" :key="record.id">
        <div class="record-heading"><strong>{{ record.learningContent || '未填写学习内容' }}</strong><span class="record-duration">{{ duration(record.actualSec) }}</span></div>
        <div class="record-meta"><span>{{ subjects[record.subjectId]?.name || '未知科目' }}</span><span>{{ record.status === 'done' ? '已完成' : '提前结束' }}</span></div>
        <div class="record-time">{{ timestamp(record.startedAt) }} → {{ timestamp(record.endedAt) }}</div>
        <p v-if="record.taskId" class="record-task">{{ taskNames.has(record.taskId) ? `关联任务：${taskNames.get(record.taskId)}` : '已关联任务' }}</p>
        <p v-if="record.note" class="record-note">{{ record.note }}</p>
      </li>
    </ol>
  </details>
</template>

<style scoped>
.session-history{margin-top:14px;border-top:1px solid var(--line);padding-top:12px;font-size:13px}
summary{cursor:pointer;font-weight:600;color:var(--ink);min-height:32px}
.history-hint{font-size:12px;color:var(--sub);margin:0 0 8px}
ol{list-style:none;padding:0;margin:0;max-height:380px;overflow:auto}
li{padding:12px 0;border-bottom:1px solid var(--line);min-width:0}
li:last-child{border-bottom:0}
.record-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.record-heading strong{min-width:0;overflow-wrap:anywhere}
.record-duration{flex-shrink:0;font-variant-numeric:tabular-nums;color:var(--primary)}
.record-meta{display:flex;gap:12px;margin-top:5px;color:var(--sub)}
.record-time{margin-top:5px;font-size:12px;color:var(--sub);overflow-wrap:anywhere}
.record-task,.record-note{margin:6px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}
.record-task{color:var(--sub)}
</style>
