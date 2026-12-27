<script setup>
import { computed, ref, watch } from 'vue'
import { localAccountScope, uid } from '../../../platform/db'
import { http } from '../../../platform/http/client'
import { syncNow, waitForSync } from '../../../platform/sync/engine'
import { useToast } from '../../../shared/composables/useToast'
import { todayKey } from '../../../shared/utils/date'

const props = defineProps({
  anchor: { type: Object, required: true },
  scope: { type: String, required: true },
  task: { type: Object, required: true },
})
const emit = defineEmits(['saved', 'busy'])
const { toast } = useToast()
const account = localAccountScope()
const rolling = props.scope === 'roll'
const count = ref(5)
const path = '/v3/task-series/' + props.anchor.recurringSeries.id + (rolling ? '/roll' : '/edit')
const frequency = ref('')
const start = ref(props.anchor.scheduledDay >= todayKey() ? props.anchor.scheduledDay : todayKey())
const weekdays = ref([1])
const interval = ref(1)
const error = ref('')
const busy = ref(false)
const plan = ref(null)
const draft = computed(() =>
  JSON.stringify(
    rolling
      ? { count: count.value }
      : {
          scope: props.scope,
          anchor: props.anchor.id,
          anchor_revision: props.anchor._rev,
          task: Object.fromEntries(
            Object.entries(props.task).filter(([field, value]) => props.anchor[field] !== value),
          ),
          rule: frequency.value
            ? {
                frequency: frequency.value,
                start: start.value,
                ...(frequency.value === 'weekly'
                  ? { weekdays: weekdays.value, interval: interval.value }
                  : {}),
              }
            : null,
        },
  ),
)
watch(draft, () => {
  error.value = ''
  plan.value = null
})
async function checkLocal() {
  account.assertCurrent()
  await waitForSync()
  account.assertCurrent()
  const { outbox, syncMeta } = account.db
  if (
    (await outbox.where('type').anyOf(['task', 'session']).count()) ||
    (await syncMeta
      .where('key')
      .startsWith('conflict:')
      .filter((row) => ['task', 'session'].includes(row.value?.type))
      .count())
  )
    throw new Error('请先同步任务和计时记录并处理冲突，再重新预览')
  account.assertCurrent()
}
async function submit() {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  error.value = ''
  const original = draft.value
  const preview = plan.value
  try {
    const body = JSON.parse(original)
    if (!rolling && !body.rule && !Object.keys(body.task).length)
      throw new Error('请修改任务内容或选择新的排期')
    await checkLocal()
    if (original !== draft.value || preview !== plan.value) return
    if (!preview) {
      const result = await http.post(path + '/preview', body)
      account.assertCurrent()
      if (original === draft.value) plan.value = { ...result, operation_id: uid('edit_') }
      return
    }
    await http.post(path, {
      ...body,
      confirmed: true,
      snapshot: preview.snapshot,
      operation_id: preview.operation_id,
    })
    account.assertCurrent()
    await waitForSync()
    account.assertCurrent()
    if (!(await syncNow())) throw new Error('已提交，联网后重试核对')
    account.assertCurrent()
    emit('saved')
    toast(
      rolling
        ? '已续排 ' + preview.dates.length + ' 项'
        : '已更新 ' + preview.changes.length + ' 项重复任务',
    )
  } catch (e) {
    if (!account.isCurrent()) return
    if (e.status === 409) {
      plan.value = null
      await syncNow()
    }
    if (account.isCurrent()) error.value = e.message || '请联网后重试同一操作'
  } finally {
    busy.value = false
    emit('busy', false)
  }
}
</script>
<template>
  <section aria-label="批量调整重复任务" class="range">
    <template v-if="rolling">
      <label
        >续排次数<input
          v-model.number="count"
          type="number"
          class="input"
          min="1"
          max="30"
          :disabled="busy"
      /></label>
      <p>沿用最新常规实例的内容和重复方式，从已有排期之后续排。每批最多 30 项，不改原任务。</p>
      <div v-if="plan" role="status" class="preview">
        <strong>{{ plan.task.title }} · 版本 {{ plan.version }}</strong>
        <p>
          {{ plan.task.estimatedMin || '未估算' }}{{ plan.task.estimatedMin ? ' 分钟 / 项' : '' }}
        </p>
        <p>{{ plan.dates.join('、') }}</p>
      </div>
    </template>
    <template v-else>
      <label
        >调整排期
        <select v-model="frequency" class="input" :disabled="busy">
          <option value="">保留原排期</option>
          <option value="daily">每天</option>
          <option value="weekdays">工作日</option>
          <option value="weekly">按星期</option>
          <option value="monthly">每月同日</option>
        </select>
      </label>
      <template v-if="frequency">
        <label
          >新排期首日<input v-model="start" class="input" type="date" :disabled="busy"
        /></label>
        <template v-if="frequency === 'weekly'">
          <label
            >间隔周数<input
              v-model.number="interval"
              type="number"
              min="1"
              max="52"
              class="input"
              :disabled="busy"
          /></label>
          <div>
            <label v-for="(d, i) in '一二三四五六日'" :key="d">
              <input v-model="weekdays" type="checkbox" :value="i + 1" :disabled="busy" />周{{ d }}
            </label>
          </div>
        </template>
      </template>
      <p>按原始顺序调整今天起的未开始任务。保留已完成、已计时和单次例外，只替换本次改动的字段。</p>
      <div v-if="plan" role="status" class="preview">
        <strong
          >版本 {{ plan.version }} · 调整 {{ plan.changes.length }} 项 · 保留
          {{ plan.protected }} 项</strong
        >
        <p v-for="row in plan.changes" :key="row.id">{{ row.from }} → {{ row.to }}</p>
      </div>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <button type="button" class="btn btn-primary btn-block" :disabled="busy" @click="submit">
      {{
        busy
          ? '核对中…'
          : rolling
            ? plan
              ? '确认续排 ' + plan.dates.length + ' 项'
              : '预览续排'
            : plan
              ? '确认调整 ' + plan.changes.length + ' 项'
              : '预览批量调整'
      }}
    </button>
  </section>
</template>
<style scoped>
.range {
  display: grid;
  gap: 12px;
  font-size: 14px;
  line-height: 1.6;
  min-width: 0;
}
.range p {
  margin: 0;
}
.preview {
  border: 1px solid var(--primary);
  border-radius: 12px;
  padding: 12px;
  max-height: 210px;
  overflow: auto;
}
.range .input {
  width: 100%;
  min-width: 0;
}
.range [role='alert'] {
  color: var(--danger);
}
</style>
