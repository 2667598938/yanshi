<script setup>
import { onBeforeUnmount, ref, shallowRef } from 'vue'
import { liveQuery } from 'dexie'
import { inspectRejectedProfile, repairRejectedProfile } from '../sync/engine'
import { profileLabels } from '../utils/profileValidation'
import { useToast } from '../composables/useToast'
import { useProfileStore } from '../stores/profile'

const props = defineProps({ captureScope: { type: Function, required: true } })
const scope = props.captureScope()
const { toast } = useToast()
const profile = useProfileStore()
const row = shallowRef()
const draft = ref({})
const busy = ref(false)
const error = ref('')
const subscription = liveQuery(() => inspectRejectedProfile(scope.db)).subscribe({
  next(value) {
    if (!scope.isCurrent() || JSON.stringify(value) === JSON.stringify(row.value)) return
    row.value = value
    error.value = ''
    draft.value = {}
    for (const key of value?.profileIssue ?? []) {
      const previous = value.record.value[key]
      draft.value[key] = ['notify_enabled', 'onboarding_state'].includes(key)
        ? null
        : typeof previous === 'string'
          ? previous
          : ''
    }
  },
  error() {
    if (scope.isCurrent()) error.value = '无法读取待修正资料，请重新打开此页'
  },
})
onBeforeUnmount(() => subscription.unsubscribe())

async function save() {
  if (busy.value || !scope.isCurrent()) return
  busy.value = true
  error.value = ''
  try {
    await repairRejectedProfile(scope, row.value, { ...draft.value })
    if (!scope.isCurrent()) return
    await profile.load(true)
    if (scope.isCurrent()) toast('资料已修正，已加入同步队列')
  } catch (e) {
    if (scope.isCurrent()) error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form v-if="row" class="card repair" aria-label="修正个人资料" @submit.prevent="save">
    <h3>个人资料待修正</h3>
    <p>以下内容未能同步，原值已保留在本机。其他记录可继续同步。</p>
    <label v-for="key of row.profileIssue" :key="key">
      {{ profileLabels[key] }}
      <small>本机原值：{{ JSON.stringify(row.record.value[key]) }}</small>
      <select v-if="key === 'notify_enabled'" v-model="draft[key]" :aria-label="profileLabels[key]">
        <option disabled :value="null">请选择</option>
        <option :value="true">开启</option>
        <option :value="false">关闭</option>
      </select>
      <select
        v-else-if="key === 'onboarding_state'"
        v-model="draft[key]"
        :aria-label="profileLabels[key]"
      >
        <option disabled :value="null">请选择</option>
        <option value="">重新引导</option>
        <option value="skipped">已跳过</option>
        <option value="done">已完成</option>
      </select>
      <textarea
        v-else-if="key === 'custom_motto' || key === 'signature'"
        v-model="draft[key]"
        :aria-label="profileLabels[key]"
      />
      <input
        v-else
        v-model="draft[key]"
        :aria-label="profileLabels[key]"
        :inputmode="key === 'daily_goal_min' ? 'numeric' : 'text'"
        :placeholder="key === 'exam_date' ? '年-月-日，留空清除日期' : ''"
      />
    </label>
    <button type="submit" :disabled="busy">保存修正并同步</button>
  </form>
  <p v-if="error" role="alert">{{ error }}</p>
</template>

<style scoped>
.repair,
label {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}
.repair {
  padding: 16px;
  margin-bottom: 12px;
  font-size: 14px;
  overflow-wrap: anywhere;
}
h3,
p {
  margin: 0;
}
p,
small {
  color: var(--sub);
}
input,
textarea,
select,
button {
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: inherit;
  background: transparent;
}
button {
  font-weight: 600;
  color: var(--primary-deep);
}
</style>
