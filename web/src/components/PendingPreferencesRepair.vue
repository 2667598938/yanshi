<script setup>
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { liveQuery } from 'dexie'
import { inspectRejectedPreferences, repairRejectedPreferences } from '../sync/engine'
import { preferenceRepairPlan, useLearningSettingsStore } from '../stores/learningSettings'
import { useToast } from '../composables/useToast'

const props = defineProps({ captureScope: { type: Function, required: true } })
const scope = props.captureScope()
const settings = useLearningSettingsStore()
const { toast } = useToast()
const row = shallowRef()
const busy = ref(false)
const error = ref('')
const labels = {
  bulletText: '个人寄语',
  bulletEnabled: '寄语开关',
  focusMin: '专注分钟数',
  shortBreakMin: '短休分钟数',
  longBreakMin: '长休分钟数',
  longBreakEvery: '长休间隔',
  majorTrack: '专业方向',
  planningBudgetMin: '学习预算（分钟）',
}
const changes = computed(() => preferenceRepairPlan(row.value?.record.value).changes)
const subscription = liveQuery(() => inspectRejectedPreferences(scope.db)).subscribe({
  next(value) {
    if (!scope.isCurrent() || JSON.stringify(value) === JSON.stringify(row.value)) return
    row.value = value
    error.value = ''
  },
  error() {
    if (scope.isCurrent()) error.value = '无法读取待修正偏好，请重新打开此页'
  },
})
onBeforeUnmount(() => subscription.unsubscribe())

async function save() {
  if (busy.value || !scope.isCurrent()) return
  busy.value = true
  try {
    await repairRejectedPreferences(scope, row.value)
    if (!scope.isCurrent()) return
    await settings.load(true)
    if (scope.isCurrent()) toast('学习偏好已修正，已加入同步队列')
  } catch (e) {
    if (scope.isCurrent()) error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="row" class="card repair" aria-label="修正学习偏好">
    <h3>学习偏好待修正</h3>
    <p>原值已保留在本机，其他记录可继续同步。请核对改动后再确认。</p>
    <div v-for="item in changes" :key="item.key">
      <template v-if="item.removed">将移除不支持的字段「{{ item.key }}」</template>
      <template v-else>
        <strong>{{ labels[item.key] }}</strong>
        <span>原值 {{ JSON.stringify(item.raw) }}</span>
        <span>改为 {{ JSON.stringify(item.next) }}</span>
      </template>
    </div>
    <button v-if="changes.length" type="button" :disabled="busy" @click="save">
      确认修正学习偏好并同步
    </button>
    <p v-else>暂时无法修正，请保留本机数据并检查客户端版本。</p>
  </section>
  <p v-if="error" role="alert">{{ error }}</p>
</template>

<style scoped>
.repair {
  margin-bottom: 12px;
  padding: 16px;
  font-size: 14px;
  overflow-wrap: anywhere;
}
h3 {
  font-size: 16px;
  margin: 0;
}
p {
  color: var(--sub);
}
div {
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
span {
  display: block;
  margin-top: 5px;
  white-space: pre-wrap;
}
button {
  width: 100%;
  min-height: 44px;
  color: var(--primary-deep);
  font-weight: 600;
  border: 1px solid var(--line);
  border-radius: 10px;
}
</style>
