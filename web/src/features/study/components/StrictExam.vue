<template>
  <section class="glass-card strict-exam" aria-label="严格纸笔模考">
    <div class="exam-row">
      <h2>严格纸笔模考</h2>
      <button class="btn btn-outline" :disabled="scoresBusy || !!busy" @click="query">
        {{ ready ? '回查场次' : '开始或回查' }}
      </button>
    </div>
    <p class="hint">自备试卷，连续计时 180 分钟。普通模考和手工录分相互独立。</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="localError" role="alert">{{ localError }}</p>
    <details v-for="item in visibleCandidates" :key="item.key" open>
      <summary>
        本地未确认稿 · {{ item.year }} 年 {{ item.subject }} · 依据第 {{ item.revision }} 版 ·
        不计入正式答卷
      </summary>
      <pre>{{ item.answer || '（空白稿）' }}</pre>
      <div class="exam-row">
        <button
          v-if="editable && item.attempt === row?.attempt_id"
          class="btn btn-outline"
          :disabled="scoresBusy || !!busy || dirty || uncertain"
          @click="adopt(item)"
        >
          采用本地稿
        </button>
        <button class="btn-ghost" :disabled="scoresBusy || !!busy" @click="remove(item)">
          清除本地稿
        </button>
      </div>
    </details>
    <template v-if="ready">
      <template v-if="row && !checkingSealed">
        <strong>{{ row.year }} 年 · {{ row.subject }} · 第 {{ row.revision }} 版</strong>
        <div v-if="open" class="clock" role="timer">剩余 {{ clock }}</div>
        <p v-else role="status">
          {{ row.state === 'expired' ? '到时已封卷' : '已交卷' }} · 未自动评分
        </p>
        <p v-if="open && !row.writable">本设备只读。接管后原设备将不能提交。</p>
        <ExamQuestions
          :key="row.attempt_id"
          :answer="draft"
          :editable="editable && (!busy || busy === 'save')"
          @append="appendQuestion"
          @jump="locate"
        />
        <label class="field"
          >答题稿
          <textarea
            ref="answerField"
            :value="draft"
            @input="edit($event.target.value, $event.isComposing)"
            @compositionend="schedule"
            :readonly="!editable || (!!busy && busy !== 'save')"
            maxlength="10000"
            rows="5"
            placeholder="按题号填写，可留空。纸面作答请自行保管。"
          ></textarea>
        </label>
        <p role="status">
          {{
            busy === 'save'
              ? '正在保存答题稿…'
              : dirty
                ? '尚未收到服务器确认。停笔两秒后自动保存，离线稿需回查后手动采用。'
                : '已取得服务器版本'
          }}
        </p>
        <div v-if="editable" class="exam-row">
          <button
            class="btn btn-outline"
            :disabled="scoresBusy || !!busy || uncertain || !dirty"
            @click="change('save')"
          >
            保存答题稿
          </button>
          <button
            class="btn-primary"
            :disabled="scoresBusy || !!busy || uncertain"
            @click="change('submit')"
          >
            提前交卷
          </button>
        </div>
        <button
          v-else-if="open && remaining > 0"
          class="btn btn-outline"
          :disabled="scoresBusy || !!busy || uncertain"
          @click="change('takeover')"
        >
          接管答题
        </button>
      </template>
      <template v-if="!open">
        <button
          class="btn btn-outline"
          :disabled="scoresBusy || !!busy || uncertain"
          @click="archive ? clearArchive() : review()"
        >
          {{ archive ? '收起封卷记录' : '回看封卷记录' }}
        </button>
        <section v-if="archive" v-show="!checkingSealed" aria-label="封卷记录">
          <p class="hint">
            {{ archive.length ? '最近 20 场，可核对答题稿和逐题自评。' : '暂无封卷记录。' }}
          </p>
          <div class="exam-row">
            <button
              v-for="entry in archive"
              :key="entry.attempt_id"
              :disabled="scoresBusy || !!busy"
              class="btn btn-outline"
              @click="review(entry.attempt_id)"
            >
              {{ entry.year }} {{ entry.subject }} ·
              {{ new Date(entry.sealed_at).toLocaleString() }} ·
              {{ entry.state === 'expired' ? '到期封卷' : '已交卷' }}
            </button>
          </div>
          <article v-if="reviewed">
            <strong>{{ reviewed.subject }} · 第 {{ reviewed.revision }} 版 · 只读</strong>
            <pre>{{ reviewed.answer || '未提交文字' }}</pre>
            <ExamScores
              :key="reviewed.attempt_id"
              :row="reviewed"
              @busy="scoresBusy = $event"
              @exam-active="hideSealed"
            />
          </article>
        </section>
        <p class="hint">
          使用上方年份和科目。开始后锁定截止时间，暂时停用本账号的新 AI
          生成和其他计时。只封存已确认的答题稿，断线后请先回查。
        </p>
        <button
          class="btn-primary"
          :disabled="
            scoresBusy || !!busy || uncertain || !valid || !subject.trim() || candidates.length > 0
          "
          @click="start"
        >
          确认开始严格模考
        </button>
      </template>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, nextTick, onBeforeUnmount, watch } from 'vue'
import { activeAccountId, localAccountScope } from '../../../platform/db'
import { useAuthStore } from '../../account/stores/auth'
import ExamScores from './ExamScores.vue'
import ExamQuestions from './ExamQuestions.vue'
import { examDrafts } from '../utils/examDrafts'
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
  candidates = ref([]),
  error = ref(''),
  busy = ref(''),
  ready = ref(false),
  uncertain = ref(false),
  localError = ref(''),
  remaining = ref(0)
const open = computed(() => row.value?.state === 'open')
const refreshQueued = ref(false)
const checkingSealed = computed(
  () => !open.value && (refreshQueued.value || busy.value === 'query' || uncertain.value),
)
const visibleCandidates = computed(() => {
  if (checkingSealed.value) return []
  if (!open.value) return candidates.value
  return candidates.value.filter((item) => item.attempt === row.value.attempt_id)
})
const editable = computed(() => open.value && row.value.writable && remaining.value > 0)
const dirty = computed(() => !!row.value && draft.value !== row.value.answer)
const clock = computed(() => {
  const t = Math.ceil(remaining.value / 1000)
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, t % 60]
    .map((n) => String(n).padStart(2, '0'))
    .join(':')
})

let interval,
  foregroundCheck,
  nextForegroundCheck,
  idle,
  scope,
  store,
  stop,
  owner,
  local,
  live = true,
  writes = Promise.resolve()
const scoresBusy = ref(false)
const archive = ref(null),
  reviewed = ref(null)
function clearArchive() {
  scoresBusy.value = false
  archive.value = reviewed.value = null
}
function hideSealed() {
  // 在另一设备开考后，旧场次的答题稿和已展开的依据都要一并收起。
  reset()
  error.value = '本账号有在考场次，已收起旧卷。请回查当前场次。'
}
async function review(id) {
  const captured = scope
  if (!current(captured) || busy.value || scoresBusy.value || open.value || uncertain.value) return
  busy.value = 'history'
  reviewed.value = null
  error.value = ''
  try {
    const result = await http.get(api + '/history' + (id ? '/' + encodeURIComponent(id) : ''))
    if (!current(captured) || open.value) return
    if (id) reviewed.value = result
    else archive.value = result
  } catch (e) {
    if (current(captured)) {
      if (e.code === 40948) return hideSealed()
      clearArchive()
      error.value = e.message || '无法读取封卷记录，请先回查场次。'
    }
  } finally {
    if (current(captured)) busy.value = ''
  }
}
function reset() {
  refreshQueued.value = false
  clearArchive()
  clearTimeout(idle)
  clearInterval(interval)
  foregroundCheck?.abort()
  foregroundCheck = null
  scope = store = local = null
  row.value = null
  draft.value = error.value = localError.value = busy.value = ''
  ready.value = uncertain.value = false
  candidates.value = []
  stop?.()
  stop = null
}
function current(captured) {
  return (
    live && captured && captured === scope && captured.isCurrent() && owner === activeAccountId()
  )
}
function connect() {
  if (current(scope)) return true
  reset()
  const auth = useAuthStore()
  owner = activeAccountId()
  if (!owner || owner !== auth.user?.id) {
    error.value = '请先登录并等待账号切换完成'
    return false
  }
  scope = localAccountScope()
  store = examDrafts(scope, owner)
  stop = watch(() => auth.user?.id, reset, { flush: 'sync' })
  return current(scope)
}

function persist(task) {
  const captured = scope,
    db = store
  writes = writes
    .then(async () => {
      if (captured.isCurrent()) await task(db)
    })
    .catch(() => {
      if (current(captured)) localError.value = '本机草稿读写失败，离开前请另行保管答题稿。'
    })
  return writes
}
function remove(entry) {
  const captured = scope
  return persist(async (db) => {
    await db.remove(entry)
    if (current(captured))
      candidates.value = candidates.value.filter((x) => x.version !== entry.version)
  })
}

const answerField = ref(null)
function locate(offset) {
  const field = answerField.value
  if (!field) return
  field.focus()
  field.setSelectionRange(offset, offset)
}
async function appendQuestion(answer) {
  if (!editable.value || (busy.value && busy.value !== 'save')) return
  const attempt = row.value.attempt_id
  edit(answer)
  await nextTick()
  if (row.value?.attempt_id === attempt && draft.value === answer) locate(answer.length)
}

function schedule() {
  clearTimeout(idle)
  if (dirty.value && !uncertain.value && editable.value) {
    idle = setTimeout(() => change('save'), 2000)
  }
}
function edit(answer, composing = false, source = null) {
  if (!current(scope) || !editable.value) return
  draft.value = answer
  // 保存途中即使改回上一版也应保留，直到服务器回执到达。
  if (!dirty.value && !busy.value && !uncertain.value) {
    if (local) remove(local)
    local = null
  } else {
    const entry = store.make(row.value, answer, local?.key)
    local = entry
    persist(async (db) => {
      await db.put(entry)
      if (source) {
        await db.remove(source)
        if (db === store)
          candidates.value = candidates.value.filter((x) => x.version !== source.version)
      }
    })
  }
  if (composing) clearTimeout(idle)
  else schedule()
}
function adopt(entry) {
  if (
    !current(scope) ||
    entry.attempt !== row.value?.attempt_id ||
    busy.value ||
    !editable.value ||
    dirty.value ||
    uncertain.value
  )
    return
  // 新稿先落库，成功后才能移除旧候选。
  edit(entry.answer, false, entry)
}
function accept(value, newerInput) {
  clearInterval(interval)
  if (!open.value || value?.attempt_id !== row.value?.attempt_id) {
    nextForegroundCheck = performance.now() + 30_000
  }
  row.value = value
  if (!newerInput) draft.value = value?.answer ?? ''
  ready.value = true
  uncertain.value = false
  if (!open.value) return
  const end = performance.now() + value.deadline - value.server_now
  function tick() {
    const now = performance.now()
    remaining.value = Math.max(0, end - now)
    if (!remaining.value && !busy.value) {
      clearInterval(interval)
      query()
    } else if (remaining.value && now >= nextForegroundCheck) {
      checkForeground()
    }
  }
  tick()
  interval = setInterval(tick, 500)
}

function reconcile(value, sent, newerInput) {
  const pending = local
  if (!newerInput) {
    local = null
    if (pending && (pending.attempt !== value?.attempt_id || pending.answer !== value.answer)) {
      candidates.value = [...candidates.value.filter((x) => x.key !== pending.key), pending]
    }
  }
  accept(value, newerInput)
  if (sent && value?.attempt_id === sent.attempt && sent.answer === value.answer) remove(sent)
}

async function checkForeground() {
  const captured = scope
  const original = row.value
  if (!current(captured) || document.hidden || foregroundCheck || busy.value || uncertain.value)
    return
  const controller = new AbortController()
  foregroundCheck = controller
  nextForegroundCheck = performance.now() + 30_000
  const timeout = setTimeout(() => controller.abort(), 10_000)
  try {
    const value = await http.get(api + '/latest', { signal: controller.signal })
    if (!current(captured) || controller.signal.aborted || document.hidden || busy.value) return
    if (row.value !== original) return
    if (
      value?.attempt_id === original.attempt_id &&
      value.state === original.state &&
      value.revision === original.revision &&
      value.writable === original.writable &&
      value.deadline === original.deadline
    )
      return
    clearTimeout(idle)
    reconcile(value, local, false)
  } catch {
    // The background read does not establish uncertainty about a write.
  } finally {
    clearTimeout(timeout)
    if (foregroundCheck === controller) foregroundCheck = null
  }
}

async function request(kind, run) {
  const captured = scope
  if (!current(captured) || busy.value || scoresBusy.value) return
  foregroundCheck?.abort()
  foregroundCheck = null
  clearTimeout(idle)
  if (kind !== 'query') clearArchive()
  const sent = local
  busy.value = kind
  error.value = ''
  try {
    const value = await run()
    if (!current(captured)) return
    // 仍是同一封卷时保留未提交的自评。新场次不得带入旧卷或答案键。
    if (
      archive.value &&
      (value?.state === 'open' ||
        !value ||
        value.attempt_id !== row.value?.attempt_id ||
        value.sealed_at !== row.value?.sealed_at ||
        value.revision !== row.value?.revision)
    )
      clearArchive()
    const newer = kind === 'save' && local !== sent && value?.writable && value.state === 'open'
    reconcile(value, sent, newer)
    if (kind === 'query') {
      await persist(async (db) => {
        const saved = await db.list()
        const drafts = new Map(candidates.value.map((x) => [x.key, x]))
        for (const item of saved) {
          if (item.attempt === value?.attempt_id && item.answer === value.answer) {
            await db.remove(item)
            drafts.delete(item.key)
          } else drafts.set(item.key, item)
        }
        if (current(captured)) candidates.value = [...drafts.values()]
      })
    }
    if (current(captured) && newer) schedule()
  } catch (e) {
    if (current(captured)) {
      if (kind === 'query' && e.code === 40948) return hideSealed()
      uncertain.value = true
      error.value = (e.message || '未收到确认') + '。请回查场次核对服务器版本。'
    }
  } finally {
    if (current(captured)) busy.value = ''
  }
}
function query() {
  if (connect()) return request('query', () => http.get(api + '/latest'))
}
function start() {
  const data = {
    attempt_id: crypto.randomUUID(),
    year: props.year,
    subject: props.subject.trim(),
    confirmed: true,
  }
  return request('start', () => http.post(api, data))
}
async function change(action) {
  const original = row.value,
    captured = scope
  if (!current(captured) || !open.value || busy.value || uncertain.value) return
  if (action === 'save' && (!dirty.value || !editable.value)) return
  clearTimeout(idle)
  if (
    action !== 'save' &&
    !(await askConfirm(
      action === 'submit'
        ? '提交当前答题稿并结束计时？交卷后不能修改。'
        : '确认接管？其他设备未保存的内容不会自动转移。',
      { confirmLabel: action === 'submit' ? '确认交卷' : '确认接管' },
    ))
  ) {
    if (current(captured)) schedule()
    return
  }
  if (
    !current(captured) ||
    row.value !== original ||
    !open.value ||
    !remaining.value ||
    uncertain.value
  )
    return
  const command = { command_id: crypto.randomUUID(), action, revision: original.revision }
  if (action !== 'takeover') command.answer = draft.value
  await request(action, () => http.post(api + '/' + original.attempt_id, command))
}
function refresh() {
  if (!current(scope) || document.hidden || (!ready.value && !uncertain.value)) return
  if (scoresBusy.value || busy.value) {
    if (!open.value) refreshQueued.value = true
    return
  }
  query()
}
watch([busy, scoresBusy], () => {
  if (refreshQueued.value && !busy.value && !scoresBusy.value) {
    refreshQueued.value = false
    refresh()
  }
})
document.addEventListener('visibilitychange', refresh)
window.addEventListener('online', refresh)
onBeforeUnmount(() => {
  live = false
  reset()
  document.removeEventListener('visibilitychange', refresh)
  window.removeEventListener('online', refresh)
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
