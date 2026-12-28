<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { http } from '../../../platform/http/client'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { parseReviewMinutes } from '../utils/reviewPolicy'
import { localAccountScope } from '../../../platform/db'

const props = defineProps({ card: { type: Object, required: true }, seen: Boolean })
const emit = defineEmits(['occurrence'])
const api = '/v3/cloze-cards/' + props.card.id + '/practice'
const stamp = { version: props.card.version, created_at: props.card.created_at }
const scope = localAccountScope()
let live = true
onBeforeUnmount(() => {
  live = false
})
const current = () => live && scope.isCurrent()
const state = ref(null),
  parts = ref([]),
  busy = ref(false),
  error = ref(''),
  pending = ref(null)
const staleDraft = ref(false)
const schedule = computed(() => state.value?.schedule)
function practiceStamp(plan) {
  return plan?.complete && plan.policy?.cycle
    ? 'completed-' + plan.policy.cycle
    : (plan?.occurrence ?? null)
}
const hasDraft = computed(() => parts.value.some((p) => p.answer || p.grade))
const due = computed(
  () =>
    !staleDraft.value &&
    schedule.value?.occurrence &&
    !schedule.value.paused &&
    Number.isSafeInteger(schedule.value.due_at) &&
    schedule.value.due_at <= state.value.server_time,
)
const recordingAids = computed(() => {
  const start = schedule.value?.aids_from ?? schedule.value?.due_at
  return Number.isSafeInteger(start) && start <= state.value.server_time
})
const ready = computed(
  () =>
    parts.value.length > 0 &&
    parts.value.every((p) => p.grade === 'skipped' || (p.grade && p.answer.trim())),
)
const locked = computed(() => busy.value || !!pending.value || staleDraft.value)
const aidLabels = { none: '未使用辅助', hint: '使用提示', revealed: '已揭示' }
const grades = { remembered: '记得', again: '仍需巩固', skipped: '跳过' }
async function useAid(part, aid) {
  if (locked.value || !current()) return
  busy.value = true
  error.value = ''
  try {
    const occurrence = schedule.value?.occurrence ?? null
    const result = await http.post(api + '/aid', {
      ...stamp,
      occurrence,
      id: part.id,
      aid,
      ...(!due.value && { if_due: true }),
    })
    if (!current()) return
    if (Number.isSafeInteger(result.server_time)) state.value.server_time = result.server_time
    if (
      result.occurrence !== occurrence ||
      (recordingAids.value && !result.aids?.[part.id]) ||
      (!due.value && !Number.isSafeInteger(result.server_time))
    )
      throw new Error('未核实本轮辅助记录')
    state.value.occurrence_aids = result.aids
  } catch (e) {
    if (current()) error.value = (e.message || '辅助记录未确认') + '，请回查后重试。'
    return
  } finally {
    busy.value = false
  }
  if (part.aid !== 'revealed') part.aid = aid
}
function reset() {
  staleDraft.value = false
  error.value = ''
  parts.value = state.value.parts.map(({ id }) => ({
    id,
    answer: '',
    grade: '',
    aid: props.seen ? 'revealed' : 'none',
  }))
}
watch(
  () => props.seen,
  (flag) => {
    if (flag) for (const p of parts.value) p.aid = 'revealed'
  },
)
function grade(part) {
  if (part.grade === 'skipped') part.answer = ''
}
async function load() {
  if (busy.value || !current()) return
  busy.value = true
  error.value = ''
  try {
    const value = await http.get(api)
    if (!current()) return
    if (value.version !== stamp.version || value.created_at !== stamp.created_at) {
      state.value = null
      error.value = '卡片版本已变化，请刷新列表后再练习。'
      return
    }
    if (
      props.card.occurrence &&
      !state.value &&
      value.schedule?.occurrence !== props.card.occurrence
    ) {
      error.value = '复习轮次已变化，请刷新到期列表。'
      return
    }
    const confirmed =
      pending.value?.command_id && value.last?.command_id === pending.value.command_id
    if (
      !confirmed &&
      state.value &&
      (schedule.value?.occurrence !== value.schedule?.occurrence ||
        schedule.value?.policy?.cycle !== value.schedule?.policy?.cycle) &&
      parts.value.some((p) => p.answer || p.grade || p.aid !== 'none')
    ) {
      staleDraft.value = true
      error.value = '复习轮次已变化，旧作答仅保留在本页，请先复制需要的内容。'
    }
    state.value = value
    emit('occurrence', practiceStamp(value.schedule))
    await nextTick()
    if (!current()) return
    if (confirmed) {
      pending.value = null
      reset()
    } else if (!parts.value.length) reset()
  } catch (e) {
    if (current()) error.value = e.message || '未能读取本次记录'
  } finally {
    busy.value = false
  }
}
onMounted(load)
const names = { fixed: '固定间隔', graded: '分级', custom: '自定义' }
const selected = ref('fixed')
const customMinutes = ref('')
async function enroll() {
  if (locked.value || !current()) return
  const completed = schedule.value?.complete ? schedule.value.policy?.cycle : null
  if (schedule.value && (!completed || hasDraft.value)) return
  const kind = selected.value
  let policy = state.value.presets?.[kind]
  if (kind === 'custom') {
    const minutes = parseReviewMinutes(customMinutes.value)
    if (!minutes) {
      error.value = '请填写 1 至 8 个递增的间隔分钟数，最长一年'
      return
    }
    policy = { kind, minutes, version: 1 }
  }
  const timing = policy
    ? `本版按${names[kind]}策略复习，各轮间隔为 ${policy.minutes.join('、')} 分钟。首次在 ${policy.minutes[0]} 分钟后到期。`
    : '本版按固定间隔复习，5 分钟后首次到期。'
  busy.value = true
  error.value = ''
  try {
    const allowed = await askConfirm(
      (completed
        ? `保留第 ${completed} 个周期的记录，从第 ${completed + 1} 个周期的第一轮开始。`
        : '') +
        timing +
        '所有空位都自评记得且未使用提示或揭示才前进一级，其他结果回退一级，最低为起始级。',
      { confirmLabel: completed ? '确认重新加入' : '确认加入复习' },
    )
    if (!allowed || !current()) return
    const data = await http.post(api + '/enroll', {
      ...stamp,
      rule: 'all_independent',
      confirmed: true,
      ...(policy ? { policy } : {}),
      ...(completed ? { completed_cycle: completed } : {}),
    })
    if (!current()) return
    if (completed && data?.policy?.cycle !== completed + 1) throw new Error('周期已变化')
    state.value.schedule = data
    emit('occurrence', practiceStamp(data))
    if (completed) {
      state.value.occurrence_aids = {}
      await nextTick()
      if (current()) reset()
    }
  } catch (e) {
    if (current()) error.value = (e.message || '响应未确认') + '，请回查复习安排。'
  } finally {
    busy.value = false
  }
}
async function changeSchedule(action) {
  const plan = schedule.value
  if (!current() || locked.value || !plan?.occurrence) return
  const dueAt = Math.max(plan.scheduled_at, state.value.server_time) + 86400000
  const label = { pause: '暂停', resume: '恢复', defer: '延期' }[action]
  const message = {
    pause: '暂停后本轮不再出现在到期列表。已有作答和提示记录会保留。',
    resume: '按原排期恢复同一轮复习。已到期的卡片会重新出现在到期列表。',
    defer: '将本轮延期至 ' + new Date(dueAt).toLocaleString() + '。已用提示仍计入本轮。',
  }
  busy.value = true
  error.value = ''
  try {
    if (!(await askConfirm(message[action], { confirmLabel: '确认' + label })) || !current()) return
    const result = await http.post(api + '/schedule', {
      ...stamp,
      occurrence: plan.occurrence,
      revision: plan.revision,
      action,
      ...(action === 'defer' ? { due_at: dueAt } : {}),
    })
    if (!current()) return
    if (
      result.schedule?.occurrence !== plan.occurrence ||
      result.schedule.revision !== plan.revision + 1
    )
      throw new Error('未核实本次排期')
    state.value.schedule = result.schedule
    state.value.server_time = result.server_time
  } catch (e) {
    if (current()) error.value = (e.message || '排期未确认') + '，请回查记录。'
  } finally {
    busy.value = false
  }
}

async function submit(mode) {
  if (busy.value || !current()) return
  if (!pending.value) {
    if (staleDraft.value || !ready.value || (mode === 'scheduled' && !due.value)) return
    pending.value = {
      ...stamp,
      command_id: crypto.randomUUID(),
      mode,
      occurrence: mode === 'scheduled' ? schedule.value.occurrence : null,
      ...(mode === 'practice' ? { practice_occurrence: practiceStamp(schedule.value) } : {}),
      parts: parts.value.map((p) => ({ ...p })),
    }
  }
  busy.value = true
  error.value = ''
  try {
    const result = await http.post(api, pending.value)
    if (!current()) return
    state.value.last = result
    state.value.schedule = result.schedule
    if (result.mode === 'scheduled') {
      state.value.occurrence_aids = {}
      emit('occurrence', practiceStamp(result.schedule))
      await nextTick()
      if (!current()) return
    }
    pending.value = null
    reset()
    busy.value = false
    await load()
  } catch (e) {
    if (!current()) return
    if (e.status === 409 || e.status === 400 || e.status === 404) pending.value = null
    error.value = (e.message || '没有收到记录回执') + '，请先回查本版记录。'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section aria-label="卡片自评" class="card-practice">
    <div class="row">
      <strong>逐项回忆 · 第 {{ card.version }} 版</strong>
      <button class="btn-ghost" :disabled="busy" @click="load">回查记录</button>
    </div>
    <p role="alert" v-if="error">{{ error }}</p>
    <template v-if="state">
      <p v-if="state.last" role="status">
        上次{{ state.last.mode === 'practice' ? '自由练习' : '到期复习' }} · 未用辅助且自评记得
        {{ state.last.independent }} / {{ state.last.parts.length }} 项{{
          state.last.advanced ? ' · 已推进一轮' : ''
        }}
      </p>
      <details v-if="state.last">
        <summary>查看上次作答</summary>
        <p v-for="(part, i) in state.last.parts" :key="part.id">
          {{ i + 1 }}. {{ part.answer || '未答' }} · {{ grades[part.grade] }} ·
          {{ aidLabels[part.aid] }}
        </p>
      </details>
      <div v-if="schedule" class="schedule">
        <p v-if="schedule.complete">本周期已结束，不代表永久掌握</p>
        <template v-else>
          <p v-if="schedule.paused" role="status">
            已暂停 · 保留排期 {{ new Date(schedule.scheduled_at).toLocaleString() }}
          </p>
          <p v-else-if="due">本轮已到期</p>
          <p v-else>下次复习 {{ new Date(schedule.due_at).toLocaleString() }}</p>
          <p v-if="schedule.original_due_at && schedule.original_due_at !== schedule.scheduled_at">
            本轮原定 {{ new Date(schedule.original_due_at).toLocaleString() }}
          </p>
          <div v-if="Number.isSafeInteger(schedule.revision)" class="row">
            <button
              v-if="schedule.paused"
              class="btn btn-outline"
              :disabled="locked"
              @click="changeSchedule('resume')"
            >
              恢复复习
            </button>
            <template v-else>
              <button class="btn btn-outline" :disabled="locked" @click="changeSchedule('pause')">
                暂停复习
              </button>
              <button class="btn btn-outline" :disabled="locked" @click="changeSchedule('defer')">
                延期一天
              </button>
            </template>
          </div>
        </template>
      </div>
      <fieldset v-if="!schedule || schedule.complete" :disabled="locked">
        <legend>{{ schedule ? '重新加入本版复习' : '加入本版复习' }}</legend>
        <p v-if="schedule">新周期从第一轮开始，保留此前的作答与辅助记录。</p>
        <p v-if="schedule && hasDraft">请先记录自由练习，或清空当前作答后再开始新周期。</p>
        <template v-if="state.presets">
          <label
            >策略
            <select v-model="selected" aria-label="本版复习策略">
              <option value="fixed">固定八轮</option>
              <option value="graded">分级五轮</option>
              <option value="custom">自定义</option>
            </select>
          </label>
          <label v-if="selected === 'custom'"
            >递增间隔（分钟，最多八轮）
            <input
              v-model="customMinutes"
              aria-label="自定义间隔分钟数"
              placeholder="如 5，30，120"
              maxlength="80"
            />
          </label>
          <p v-else>各轮间隔 {{ state.presets[selected].minutes.join('、') }} 分钟</p>
        </template>
        <button
          class="btn btn-outline"
          :disabled="locked || (!!schedule && hasDraft)"
          @click="enroll"
        >
          {{ schedule ? '重新加入' : '加入' }}{{ names[selected] }}复习
        </button>
      </fieldset>
      <p v-if="schedule?.policy">
        第 {{ schedule.policy.cycle }} 个周期 · {{ names[schedule.policy.kind] }} · 版本
        {{ schedule.policy.version }} · 各轮间隔 {{ schedule.policy.minutes.join('、') }} 分钟
      </p>
      <p>按题面顺序作答并自评。可输入答案或记录口述要点。使用提示或查看答案会标记为辅助。</p>
      <p v-if="recordingAids">
        本轮到期后的逐项提示和揭示会保存到本轮记录，换设备后仍按辅助回忆结算。
      </p>
      <button v-if="staleDraft && !pending" class="btn btn-outline" @click="reset">
        清空旧作答，开始当前轮次
      </button>
      <fieldset v-for="(part, i) in parts" :key="part.id" :disabled="locked">
        <legend>第 {{ i + 1 }} 项 · {{ aidLabels[part.aid] }}</legend>
        <p v-if="recordingAids && state.occurrence_aids?.[part.id]">
          本轮{{ aidLabels[state.occurrence_aids[part.id]] }}，本项按辅助回忆结算。
        </p>
        <textarea
          v-model="part.answer"
          :aria-label="'第 ' + (i + 1) + ' 项作答'"
          :disabled="part.grade === 'skipped'"
          rows="2"
          maxlength="1000"
        ></textarea>
        <div class="row">
          <button class="btn-ghost" :disabled="part.aid !== 'none'" @click="useAid(part, 'hint')">
            字数提示
          </button>
          <button
            class="btn-ghost"
            :disabled="part.aid === 'revealed'"
            @click="useAid(part, 'revealed')"
          >
            揭示本项
          </button>
          <select
            v-model="part.grade"
            :aria-label="'第 ' + (i + 1) + ' 项自评'"
            @change="grade(part)"
          >
            <option value="">选择自评</option>
            <option v-for="(label, key) in grades" :key="key" :value="key">{{ label }}</option>
          </select>
        </div>
        <p v-if="part.aid === 'hint'">
          参考答案共 {{ Array.from(state.parts[i].answer).length }} 个字符
        </p>
        <p v-if="part.aid === 'revealed'">参考答案 · {{ state.parts[i].answer }}</p>
      </fieldset>
      <p>
        提交后将按版本保留作答与自评。自由练习不消耗到期轮次。到期复习仅在全部自评记得且未用辅助时前进。
      </p>
      <div class="row">
        <button
          v-if="pending"
          :disabled="busy"
          class="btn btn-outline"
          @click="submit(pending.mode)"
        >
          重试同一次提交
        </button>
        <template v-else>
          <button class="btn btn-outline" :disabled="locked || !ready" @click="submit('practice')">
            记录自由练习
          </button>
          <button
            v-if="due"
            class="btn-primary"
            :disabled="locked || !ready"
            @click="submit('scheduled')"
          >
            提交到期复习
          </button>
        </template>
      </div>
    </template>
    <p v-else-if="busy" role="status">正在读取本版记录…</p>
  </section>
</template>
<style scoped>
.card-practice {
  display: grid;
  gap: 12px;
  min-width: 0;
  overflow-wrap: anywhere;
  grid-column: 1 / -1;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
fieldset {
  min-inline-size: 0;
  margin: 0;
  border: 1px solid var(--ub-stroke);
  border-radius: 12px;
  padding: 12px;
}
fieldset label {
  display: block;
  margin-block: 8px;
}
input,
textarea,
select {
  box-sizing: border-box;
  max-width: 100%;
  padding: 10px;
  border: 1px solid var(--ub-stroke);
  background: var(--ub-panel);
  color: inherit;
  border-radius: 10px;
  font: inherit;
}
textarea {
  display: block;
  width: 100%;
  margin-bottom: 6px;
}
button,
select,
summary {
  min-height: 40px;
}
summary {
  cursor: pointer;
}
p {
  margin: 0;
  line-height: 1.65;
}
</style>
