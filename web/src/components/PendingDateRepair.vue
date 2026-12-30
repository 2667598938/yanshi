<script setup>
import { onBeforeUnmount, ref, shallowRef } from 'vue'
import { liveQuery } from 'dexie'
import { inspectRejectedDates, repairRejectedDates } from '../sync/engine'
import { dateLabels } from '../utils/learningRecordValidation'
import { useToast } from '../composables/useToast'
import { useTasksStore } from '../stores/tasks'
import { useTimeNodesStore } from '../stores/timeNodes'

const props = defineProps({ captureScope: { type: Function, required: true } })
const scope = props.captureScope()
const tasks = useTasksStore()
const nodes = useTimeNodesStore()
const { toast } = useToast()
const rows = shallowRef([])
const busy = ref(false)
const error = ref('')
const cleared = ref(new Set())
const fieldId = (item, key) => `${item.version || item.id}:${key}`

const subscription = liveQuery(() => inspectRejectedDates(scope.db)).subscribe({
  next(value) {
    if (scope.isCurrent()) rows.value = value
  },
  error() {
    if (scope.isCurrent()) error.value = '无法读取待修正日期，请重新打开此页'
  },
})
onBeforeUnmount(() => subscription.unsubscribe())

async function save(item, event) {
  if (busy.value || !scope.isCurrent()) return
  const patch = Object.fromEntries(new FormData(event.currentTarget))
  for (const key of item.dateIssue) {
    if (item.type === 'task' && cleared.value.has(fieldId(item, key))) patch[key] = ''
    else if (!patch[key]) {
      error.value = '请逐项修正日期'
      return
    }
  }
  busy.value = true
  error.value = ''
  try {
    await repairRejectedDates(scope, item, patch)
    if (!scope.isCurrent()) return
    const isTask = item.type === 'task'
    const list = await (isTask ? scope.db.tasks : scope.db.timeNodes).toArray()
    if (!scope.isCurrent()) return
    if (isTask) tasks.list = list
    else nodes.list = list
    if (scope.isCurrent()) toast('日期已修正，已加入同步队列')
  } catch (e) {
    if (scope.isCurrent()) error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="rows.length" class="card dates" aria-label="修正待同步日期">
    <h3>有 {{ rows.length }} 条记录需要修正日期</h3>
    <p>原记录已保留在本机，其他记录可继续同步。</p>
    <form v-for="item in rows" :key="item.version || item.id" @submit.prevent="save(item, $event)">
      <strong>{{ item.type === 'task' ? item.record.title : item.record.value.node_name }}</strong>
      <div v-for="key in item.dateIssue" :key="key" class="field">
        <label>
          {{ dateLabels[key] }}
          <small>
            本机原值
            {{ JSON.stringify(item.type === 'task' ? item.record[key] : item.record.value[key]) }}
          </small>
          <input
            type="date"
            :name="key"
            :aria-label="dateLabels[key]"
            :disabled="cleared.has(fieldId(item, key))"
            :required="!cleared.has(fieldId(item, key))"
          />
        </label>
        <label v-if="item.type === 'task'" class="clear">
          <input v-model="cleared" type="checkbox" :value="fieldId(item, key)" />
          清除{{ key === 'originalScheduledDay' ? '本机原排期日期' : dateLabels[key] }}
        </label>
        <small v-if="key === 'originalScheduledDay'">
          同步时会保留已有的原排期。没有历史排期时，首次排期会成为原排期。
        </small>
      </div>
      <button type="submit" :disabled="busy">确认修正日期并同步</button>
    </form>
  </section>
  <p v-if="error" role="alert">{{ error }}</p>
</template>

<style scoped>
.dates {
  padding: 16px;
  font-size: 14px;
  overflow-wrap: anywhere;
  margin-bottom: 12px;
}
h3 {
  font-size: 16px;
  margin: 0;
}
p,
small {
  color: var(--sub);
}
form,
.field,
label {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}
form {
  border-top: 1px solid var(--line);
  padding: 12px 0;
}
input[type='date'],
button {
  min-height: 44px;
  background: transparent;
  padding: 8px;
  color: inherit;
  border: 1px solid var(--line);
  border-radius: 10px;
}
.clear {
  display: flex;
  align-items: center;
  min-height: 44px;
  cursor: pointer;
}
input:disabled {
  opacity: 0.55;
}
button {
  color: var(--primary-deep);
  font-weight: 600;
}
</style>
