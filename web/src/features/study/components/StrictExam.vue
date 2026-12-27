<template>
  <section class="glass-card strict-exam" aria-label="严格纸笔模考">
    <div class="exam-row">
      <h2>严格纸笔模考</h2>
      <button class="btn btn-outline" :disabled="busy" @click="query">
        {{ ready ? '回查场次' : '开始或回查' }}
      </button>
    </div>
    <p class="hint">自备试卷，连续计时 180 分钟。普通模考和手工录分相互独立。</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="ready">
      <template v-if="row">
        <strong>{{ row.year }} 年 · {{ row.subject }} · 第 {{ row.revision }} 版</strong>
        <div v-if="open" class="clock" role="timer">剩余 {{ clock }}</div>
        <p v-else role="status">{{ row.state === 'expired' ? '到时已封卷' : '已交卷' }} · 未评分</p>
        <p v-if="open && !row.writable">本设备只读。接管后原设备将不能提交。</p>
        <label class="field"
          >答题稿
          <textarea
            v-model="draft"
            :readonly="!editable || busy"
            maxlength="10000"
            rows="5"
            placeholder="按题号填写，可留空。纸面作答请自行保管。"
          ></textarea>
        </label>
        <p role="status">
          {{ dirty ? '本页有未确认内容，离开前请保存或复制。' : '已取得服务器版本' }}
        </p>
        <div v-if="editable" class="exam-row">
          <button class="btn btn-outline" :disabled="busy || !dirty" @click="change('save')">
            保存答题稿
          </button>
          <button class="btn-primary" :disabled="busy" @click="change('submit')">提前交卷</button>
        </div>
        <button
          v-else-if="open && remaining > 0"
          class="btn btn-outline"
          :disabled="busy"
          @click="change('takeover')"
        >
          接管答题
        </button>
        <details v-if="candidate" open>
          <summary>本地未确认稿 · 不计入正式答卷</summary>
          <pre>{{ candidate }}</pre>
          <button class="btn-ghost" @click="candidate = ''">清除本地稿</button>
        </details>
      </template>
      <template v-if="!open">
        <p class="hint">
          使用上方年份和科目。开始后锁定截止时间，暂时停用本账号的新 AI
          生成和其他计时。只封存已确认的答题稿，断线后请先回查。
        </p>
        <button
          class="btn-primary"
          :disabled="busy || !valid || !subject.trim() || !!candidate"
          @click="start"
        >
          确认开始严格模考
        </button>
      </template>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
import { http } from '../../../platform/http/client'
import { askConfirm } from '../../../shared/composables/useConfirm'

const props = defineProps({
  subject: { type: String, required: true },
  year: [Number, String],
  valid: Boolean,
})
const api = '/v3/strict-exams'
const row = ref(null),
  draft = ref(''),
  candidate = ref(''),
  error = ref(''),
  busy = ref(false),
  ready = ref(false)
const remaining = ref(0)
const open = computed(() => row.value?.state === 'open')
const editable = computed(() => open.value && row.value.writable && remaining.value > 0)
const dirty = computed(() => !!row.value && draft.value !== row.value.answer)
const clock = computed(() => {
  const t = Math.ceil(remaining.value / 1000)
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, t % 60]
    .map((n) => String(n).padStart(2, '0'))
    .join(':')
})
let interval,
  live = true
function accept(value) {
  clearInterval(interval)
  if (dirty.value && draft.value !== value?.answer) candidate.value = draft.value
  row.value = value
  draft.value = value?.answer ?? ''
  ready.value = true
  if (!open.value) return
  const end = performance.now() + value.deadline - value.server_now
  function tick() {
    remaining.value = Math.max(0, end - performance.now())
    if (!remaining.value && !busy.value) {
      clearInterval(interval)
      query()
    }
  }
  tick()
  interval = setInterval(tick, 500)
}
async function request(run) {
  if (busy.value || !live) return
  busy.value = true
  error.value = ''
  try {
    const value = await run()
    if (live) accept(value)
  } catch (e) {
    error.value = (e.message || '未收到确认') + '。请回查场次核对服务器版本。'
  } finally {
    busy.value = false
  }
}
function query() {
  return request(() => http.get(api + '/latest'))
}
function start() {
  const data = {
    attempt_id: crypto.randomUUID(),
    year: props.year,
    subject: props.subject.trim(),
    confirmed: true,
  }
  return request(() => http.post(api, data))
}
async function change(action) {
  const original = row.value
  if (
    action !== 'save' &&
    !(await askConfirm(
      action === 'submit'
        ? '提交当前答题稿并结束计时？交卷后不能修改。'
        : '确认接管？其他设备未保存的内容不会自动转移。',
      { confirmLabel: action === 'submit' ? '确认交卷' : '确认接管' },
    ))
  )
    return
  if (row.value !== original || !open.value || !remaining.value) return
  const command = { command_id: crypto.randomUUID(), action, revision: original.revision }
  if (action !== 'takeover') command.answer = draft.value
  await request(() => http.post(api + '/' + original.attempt_id, command))
}
function refresh() {
  if (open.value && !document.hidden) query()
}
document.addEventListener('visibilitychange', refresh)
onBeforeUnmount(() => {
  live = false
  clearInterval(interval)
  document.removeEventListener('visibilitychange', refresh)
})
</script>

<style scoped>
.strict-exam {
  display: grid;
  gap: 12px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.exam-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.strict-exam button {
  min-height: 44px;
}
.clock {
  font-size: 1.35rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
textarea {
  display: block;
  box-sizing: border-box;
  width: 100%;
  padding: 12px;
  font: inherit;
  color: inherit;
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 12px;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font: inherit;
}
</style>
