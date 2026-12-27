<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { localAccountScope, uid } from '../../../platform/db'
import { http } from '../../../platform/http/client'
import { syncNow, waitForSync } from '../../../platform/sync/engine'
import { useToast } from '../../../shared/composables/useToast'
import { todayKey } from '../../../shared/utils/date'

const props = defineProps({ task: { type: Object, required: true }, initialDay: String })
const emit = defineEmits(['busy', 'saved'])
const { toast } = useToast()
const scope = localAccountScope()
const endpoint = '/v3/task-series'
const key = 'pendingTaskSeries'
const frequency = ref('daily')
const start = ref(props.initialDay || todayKey())
const count = ref(5)
const until = ref('')
const byEnd = ref(false)
const weekdays = ref([1])
const interval = ref(1)
const preview = ref(null)
const pending = ref(null)
const busy = ref(false)
const error = ref('')
const rule = computed(() => ({
  frequency: frequency.value,
  start: start.value,
  ...(byEnd.value ? { until: until.value } : { count: count.value }),
  ...(frequency.value === 'weekly'
    ? { weekdays: [...weekdays.value], interval: interval.value }
    : {}),
}))
const criteria = computed(() => JSON.stringify({ rule: rule.value, task: props.task }))
watch(criteria, () => {
  preview.value = null
  error.value = ''
})
onMounted(async () => {
  pending.value = (await scope.db.syncMeta.get(key))?.value || null
})

async function release(id) {
  await scope.db.transaction('rw', scope.db.syncMeta, async () => {
    if ((await scope.db.syncMeta.get(key))?.value.series_id === id)
      await scope.db.syncMeta.delete(key)
  })
  pending.value = null
}

async function verify(payload) {
  scope.assertCurrent()
  const receipt = await http.get(endpoint + '/' + payload.series_id)
  if (receipt.series_id !== payload.series_id || receipt.task_ids.length !== payload.dates.length)
    throw new Error('回执与日期不一致')
  scope.assertCurrent()
  await waitForSync()
  scope.assertCurrent()
  if (!(await syncNow())) throw new Error('已创建，待同步')
  scope.assertCurrent()
  await release(payload.series_id)
  scope.assertCurrent()
  emit('saved')
  toast('已核对重复任务，共 ' + receipt.task_ids.length + ' 项')
}

async function submit(checkOnly = false) {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  error.value = ''
  try {
    scope.assertCurrent()
    if (checkOnly) {
      await verify(pending.value)
      return
    }
    if (!pending.value && !preview.value) {
      if (!props.task.title.trim()) throw new Error('请先填写任务标题')
      const sent = criteria.value
      const data = await http.post(endpoint + '/preview', rule.value)
      scope.assertCurrent()
      if (sent === criteria.value) preview.value = data
      return
    }
    if (!pending.value) {
      const payload = {
        ...JSON.parse(criteria.value),
        series_id: uid('planned_'),
        dates: [...preview.value.dates],
        confirmed: true,
      }
      const existing = await scope.db.transaction('rw', scope.db.syncMeta, async () => {
        const prior = await scope.db.syncMeta.get(key)
        if (!prior) await scope.db.syncMeta.add({ key, value: payload })
        return prior
      })
      pending.value = existing?.value || payload
      if (existing) return
    }
    const payload = pending.value
    scope.assertCurrent()
    try {
      await http.post(endpoint, payload)
    } catch (err) {
      if ([400, 409, 413, 422].includes(err.status)) {
        await release(payload.series_id)
        throw err
      }
      // 回执可能丢失。只查原系列，不能换号重建。
    }
    await verify(payload)
  } catch (err) {
    if (scope.isCurrent())
      error.value = pending.value ? '尚未核对结果，请联网查询或重试原操作。' : err.message
  } finally {
    busy.value = false
    emit('busy', false)
  }
}
</script>

<template>
  <section aria-label="重复任务排期" class="series">
    <div v-if="pending" class="series-preview" role="status">
      <strong>待核对 · {{ pending.task.title }}</strong>
      <p>{{ pending.dates.join('、') }}</p>
      <button type="button" class="btn btn-ghost" :disabled="busy" @click="submit(true)">
        查询原操作
      </button>
    </div>
    <template v-else>
      <div class="fields">
        <label
          >重复方式
          <select v-model="frequency" class="input">
            <option value="daily">每天</option>
            <option value="weekdays">工作日（周一至周五）</option>
            <option value="weekly">按星期</option>
            <option value="monthly">每月同日</option>
          </select>
        </label>
        <label>开始日期<input v-model="start" type="date" class="input" /></label>
      </div>
      <template v-if="frequency === 'weekly'">
        <label
          >间隔周数<input v-model.number="interval" class="input" type="number" min="1" max="52"
        /></label>
        <div class="week">
          <label v-for="(day, i) in '一二三四五六日'" :key="day">
            <input v-model="weekdays" type="checkbox" :value="i + 1" />周{{ day }}
          </label>
        </div>
      </template>
      <p v-if="frequency === 'monthly'">遇到没有该日期的月份时跳过。</p>
      <div class="fields">
        <label
          >结束方式<select v-model="byEnd" class="input">
            <option :value="false">按次数</option>
            <option :value="true">按日期</option>
          </select></label
        >
        <label v-if="byEnd">结束日期<input v-model="until" class="input" type="date" /></label>
        <label v-else
          >生成次数<input v-model.number="count" class="input" type="number" min="1" max="30"
        /></label>
      </div>
      <p>按北京时间排期，每次最多 30 项，不设单独截止日。仅生成预览内的任务。</p>
      <div v-if="preview" class="series-preview">
        <strong>{{ task.title }} · 共 {{ preview.dates.length }} 项</strong>
        <p>{{ preview.dates.join('、') }}</p>
      </div>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <button type="button" class="btn btn-primary btn-block" :disabled="busy" @click="submit()">
      {{
        busy
          ? '核对中…'
          : pending
            ? '重试原操作'
            : preview
              ? '确认生成 ' + preview.dates.length + ' 项'
              : '预览排期'
      }}
    </button>
  </section>
</template>

<style scoped>
.series {
  display: grid;
  gap: 12px;
  min-width: 0;
  font-size: 14px;
}
.fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 154px), 1fr));
  gap: 10px;
}
.fields > label,
.input {
  min-width: 0;
  width: 100%;
}
.input {
  margin-top: 5px;
}
.week {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.series p {
  margin: 0;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.series-preview {
  padding: 12px;
  border: 1px solid var(--primary);
  border-radius: 12px;
  overflow-wrap: anywhere;
}
</style>
