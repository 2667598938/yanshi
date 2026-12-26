<template>
  <div class="page retest-page unbound-r2">
    <header class="page-head">
      <h1>二刷 / 重测</h1>
      <p class="sub">已有一刷记录的套卷在这里进入二刷，对比两次分数，看进步。</p>
    </header>

    <section v-if="historyStatus === 'ready'" class="glass-card">
      <label class="compare-filter"
        >按科目查看
        <select v-model="subject" aria-label="二刷科目">
          <option value="">全部科目</option>
          <option v-for="name in subjectNames" :key="name">{{ name }}</option>
        </select>
      </label>
      <div class="summary-row">
        <div class="summary-item">
          <span class="summary-label">已有一刷</span>
          <strong>{{ groups.length }} 套</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">已完成二刷</span>
          <strong>{{ doneCount }} 套</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">二刷平均变化</span>
          <strong>{{
            !comparable
              ? '按科目查看'
              : avgDelta === null
                ? '暂无对比'
                : (avgDelta >= 0 ? '+' : '') + avgDelta.toFixed(1) + ' 分'
          }}</strong>
        </div>
      </div>
      <p class="hint">仅对同一科目、相同满分口径的配对成绩计算平均变化。</p>
    </section>

    <section class="glass-card">
      <p v-if="historyStatus === 'loading'" class="empty" role="status">加载中…</p>
      <div v-else-if="historyStatus === 'failed'">
        <p class="error" role="alert">历史得分加载失败。</p>
        <button class="btn-primary" @click="load">重试加载</button>
      </div>
      <p v-else-if="!groups.length" class="empty">
        还没有一刷记录，先去「真题套卷」记一套一刷分数。
      </p>
      <ul v-else class="retest-list">
        <li v-for="g in groups" :key="g.key" class="retest-item">
          <div class="retest-main">
            <div class="retest-title">{{ g.year }} 年 · {{ g.subject }}</div>
            <div class="retest-scores">
              <span
                >一刷 <strong>{{ fmtScore(g.first.score) }} 分</strong></span
              >
              <span v-if="g.second"
                >二刷 <strong>{{ fmtScore(g.second.score) }} 分</strong></span
              >
              <span v-else class="todo">二刷未记</span>
              <span v-if="g.second && g.delta === null">满分口径不同，暂不比较</span>
              <span v-else-if="g.second" class="delta" :class="deltaClass(g.delta)">
                {{ g.delta >= 0 ? '▲ +' : '▼ ' }}{{ g.delta.toFixed(1) }} 分
              </span>
            </div>
          </div>
          <div v-if="g.delta !== null" class="ub-compare" aria-label="同一套卷两次分数对比">
            <div>
              <span>一刷</span
              ><i
                :style="{
                  width:
                    (Math.max(0, Number(g.first.score)) /
                      Math.max(1, Number(g.first.score), Number(g.second.score))) *
                      100 +
                    '%',
                }"
              ></i
              ><strong>{{ fmtScore(g.first.score) }}</strong>
            </div>
            <div>
              <span>二刷</span
              ><i
                :class="{ decreased: g.delta < 0 }"
                :style="{
                  width:
                    (Math.max(0, Number(g.second.score)) /
                      Math.max(1, Number(g.first.score), Number(g.second.score))) *
                      100 +
                    '%',
                }"
              ></i
              ><strong>{{ fmtScore(g.second.score) }}</strong>
            </div>
            <small>以本套卷两次较高分为图示上限，非满分比例</small>
          </div>
          <div class="retest-actions">
            <template v-if="!g.second">
              <template v-if="editingKey === g.key">
                <input
                  v-model.number="retestScore"
                  type="number"
                  min="0"
                  :max="g.first.total_score || 1000"
                  step="0.5"
                  class="score-input"
                  placeholder="二刷分数"
                  aria-label="二刷分数"
                />
                <button
                  class="btn-primary"
                  :disabled="!validScore(g) || busy"
                  @click="saveRetest(g)"
                >
                  保存二刷
                </button>
                <button class="btn-ghost" @click="editingKey = null">取消</button>
              </template>
              <button v-else class="btn-primary" @click="startRetest(g)">进入二刷</button>
            </template>
            <button v-else class="btn-danger" :disabled="busy" @click="removeRetest(g)">
              删除二刷重记
            </button>
          </div>
        </li>
      </ul>
      <p v-if="error" class="error">{{ error }}</p>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { http } from '../../../platform/http/client'
import { sameScale } from '../utils/paperAnalysis'
import { loadPaperScores } from '../api/paperScores'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { useToast } from '../../../shared/composables/useToast'

const { toast } = useToast()

const records = ref([])
const historyStatus = ref('loading')
const busy = ref(false)
const error = ref('')
const editingKey = ref(null)
let viewActive = true
onBeforeUnmount(() => {
  viewActive = false
})
const retestScore = ref(null)

const subject = ref('')
const subjectNames = computed(() => [...new Set(records.value.map((row) => row.subject))])
const groups = computed(() => {
  const map = new Map()
  for (const r of records.value) {
    const key = `${r.year}|${r.subject}`
    if (!map.has(key))
      map.set(key, { key, year: r.year, subject: r.subject, first: null, second: null })
    const g = map.get(key)
    if (r.attempt === 1) g.first = r
    if (r.attempt === 2) g.second = r
  }
  return [...map.values()]
    .filter((g) => g.first && (!subject.value || g.subject === subject.value))
    .sort((a, b) => b.year - a.year || a.subject.localeCompare(b.subject))
    .map((g) => ({
      ...g,
      delta:
        g.second && sameScale([g.first, g.second])
          ? Number(g.second.score) - Number(g.first.score)
          : null,
    }))
})
const doneCount = computed(() => groups.value.filter((g) => g.second).length)
const comparable = computed(() => {
  const pairs = groups.value.filter((g) => g.delta !== null)
  return new Set(pairs.map((g) => g.subject)).size <= 1 && sameScale(pairs.map((g) => g.first))
})
const avgDelta = computed(() => {
  if (!comparable.value) return null
  const deltas = groups.value.filter((g) => g.delta !== null).map((g) => g.delta)
  if (!deltas.length) return null
  return deltas.reduce((s, d) => s + d, 0) / deltas.length
})

function fmtScore(score) {
  const n = Number(score)
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}
function deltaClass(delta) {
  if (delta > 0) return 'up'
  if (delta < 0) return 'down'
  return 'flat'
}

function startRetest(g) {
  editingKey.value = g.key
  retestScore.value = null
  error.value = ''
}

function validScore(g) {
  return (
    Number.isFinite(retestScore.value) &&
    retestScore.value >= 0 &&
    retestScore.value <= (g.first.total_score || 1000)
  )
}

async function saveRetest(g) {
  if (!validScore(g) || busy.value || historyStatus.value !== 'ready') return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/paper-scores', {
      year: g.year,
      subject: g.subject,
      score: Number(retestScore.value),
      attempt: 2,
      ...(g.first.total_score ? { total_score: g.first.total_score } : {}),
    })
    if (!viewActive) return
    records.value.push(row)
    editingKey.value = null
    retestScore.value = null
    toast('二刷分数已记录')
  } catch (e) {
    error.value = e.message || '保存失败'
  } finally {
    busy.value = false
  }
}

async function removeRetest(g) {
  if (busy.value || historyStatus.value !== 'ready') return
  busy.value = true
  try {
    if (
      !(await askConfirm(
        `删除 ${g.year} 年「${g.subject}」的第 ${2} 次得分？删除后需要重新录入。`,
        { danger: true, confirmLabel: '删除得分' },
      )) ||
      !viewActive
    )
      return
    await http.del(`/v3/paper-scores/${g.second.id}`)
    if (!viewActive) return
    records.value = records.value.filter((r) => r.id !== g.second.id)
    toast('二刷已删除，可重新记录')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

async function load() {
  historyStatus.value = 'loading'
  try {
    const history = await loadPaperScores(() => viewActive)
    if (!history) return
    records.value = history
    historyStatus.value = 'ready'
  } catch {
    if (viewActive) historyStatus.value = 'failed'
  }
}

onMounted(load)
</script>

<style scoped>
.compare-filter {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}
.compare-filter select {
  border: 1px solid var(--line);
  border-radius: 10px;
  min-height: 44px;
  padding: 0 12px;
  max-width: 100%;
}
.retest-title {
  overflow-wrap: anywhere;
}

.page {
  max-width: 860px;
  margin: 0 auto;
  padding: 20px 16px 80px;
}
.page-head h1 {
  font-size: 22px;
  margin: 0 0 4px;
  color: #1e1b4b;
}
.page-head .sub {
  margin: 0 0 16px;
  color: #64748b;
  font-size: 14px;
}
.glass-card {
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 16px;
  padding: 18px;
  margin-bottom: 16px;
  box-shadow: 0 8px 24px rgba(79, 70, 229, 0.08);
}
.summary-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.summary-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.summary-label {
  font-size: 12px;
  color: #64748b;
}
.summary-item strong {
  font-size: 18px;
  color: #1e1b4b;
}
.hint {
  font-size: 12px;
  color: #94a3b8;
  margin: 10px 0 0;
}
.empty {
  color: #94a3b8;
  font-size: 14px;
  text-align: center;
  padding: 24px 0;
  margin: 0;
}
.retest-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.retest-item {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
  align-items: center;
  border: 1px solid #e0e7ff;
  border-radius: 12px;
  padding: 14px;
  background: #fff;
}
.retest-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
}
.retest-scores {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 6px;
  font-size: 14px;
  color: #475569;
}
.retest-scores strong {
  color: #1e1b4b;
}
.todo {
  color: #94a3b8;
}
.delta {
  font-weight: 700;
}
.delta.up {
  color: #059669;
}
.delta.down {
  color: #dc2626;
}
.delta.flat {
  color: #64748b;
}
.retest-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.score-input {
  width: 110px;
  border: 1px solid #c7d2fe;
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 14px;
  background: #fff;
  color: #1e293b;
}
.btn-primary {
  background: linear-gradient(135deg, #4f46e5, #8b5cf6);
  color: #fff;
  border: none;
  border-radius: 10px;
  padding: 8px 16px;
  font-size: 14px;
  cursor: pointer;
}
.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-ghost {
  background: #eef2ff;
  color: #4f46e5;
  border: 1px solid #c7d2fe;
  border-radius: 8px;
  padding: 7px 12px;
  font-size: 13px;
  cursor: pointer;
}
.btn-danger {
  background: #fff;
  color: #dc2626;
  border: 1px solid #fecaca;
  border-radius: 8px;
  padding: 7px 12px;
  font-size: 13px;
  cursor: pointer;
}
.error {
  color: #dc2626;
  font-size: 13px;
  margin: 12px 0 0;
}
</style>

<style scoped>
/* Unbound R2: local presentation only; existing data/store contracts remain authoritative. */
@keyframes ub-r2-rise {
  from {
    opacity: 0;
    transform: translateY(5px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes ub-r2-grow-x {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}
@keyframes ub-r2-grow-y {
  from {
    transform: scaleY(0);
  }
  to {
    transform: scaleY(1);
  }
}
@media (prefers-reduced-motion: reduce) {
  .unbound-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.unbound-r2 {
  --ub-panel: var(--card, #fff);
  --ub-stroke: var(--line, #e2e8f0);
  --ub-blue: var(--primary, #2866d2);
  --ub-muted: var(--sub, #64748b);
  min-width: 0;
}
.unbound-r2 :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-blue);
  outline-offset: 3px;
}
.unbound-r2 .glass-card {
  background: var(--ub-panel);
  border: 1px solid var(--ub-stroke);
  border-radius: 18px;
  box-shadow: 0 4px 20px #243a5e08;
  backdrop-filter: none;
}
.unbound-r2 .page-head h1 {
  color: var(--ink);
  font-size: clamp(24px, 3vw, 32px);
  letter-spacing: -0.035em;
  font-weight: 650;
}
.unbound-r2 .page-head .sub {
  color: var(--ub-muted);
  line-height: 1.65;
}
.unbound-r2 .glass-card h2 {
  color: var(--ink);
  font-weight: 650;
}
.unbound-r2 .summary-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 10px;
}
.unbound-r2 .summary-item {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--ub-stroke);
  border-radius: 12px;
}
.unbound-r2 .summary-item strong {
  font-size: clamp(18px, 2.5vw, 26px);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.unbound-r2 .summary-label,
.unbound-r2 .hint {
  color: var(--ub-muted);
}
.unbound-r2 .field :is(input, select, textarea),
.unbound-r2 .list-head select {
  background: var(--ub-panel);
  color: var(--ink);
  border-color: var(--ub-stroke);
  min-height: 44px;
}
.unbound-r2 :is(.btn-primary, .btn-ghost, .btn-danger) {
  min-height: 40px;
}
.unbound-r2 .btn-primary {
  background: var(--ub-blue);
}
.unbound-r2 .empty {
  padding: 30px 12px;
  color: var(--ub-muted);
}
@media (max-width: 520px) {
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .unbound-r2 .summary-item {
    padding: 11px;
  }
  .unbound-r2 .glass-card {
    padding: 14px;
  }
  .unbound-r2 .field :is(input, textarea, select) {
    font-size: 16px;
  }
}
.unbound-r2 .retest-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  border: 1px solid var(--ub-stroke);
  background: var(--ub-panel);
  border-radius: 15px;
  padding: 16px;
  gap: 14px;
}
.unbound-r2 .retest-main {
  min-width: 0;
}
.unbound-r2 .retest-title,
.unbound-r2 .retest-scores strong {
  color: var(--ink);
}
.unbound-r2 .retest-actions {
  flex-wrap: wrap;
}
.ub-compare {
  grid-column: 1/-1;
  grid-row: 2;
  display: grid;
  gap: 7px;
  min-width: 0;
}
.ub-compare > div {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 48px;
  gap: 8px;
  align-items: center;
  font-size: 12px;
  min-width: 0;
}
.ub-compare i {
  display: block;
  min-height: 8px;
  border-radius: 6px;
  background: #8da8c9;
  transform-origin: left;
  animation: ub-r2-grow-x 0.6s both;
  transition: width 0.4s;
}
.ub-compare > div:nth-child(2) i {
  background: #269b82;
}
.ub-compare > div:nth-child(2) i.decreased {
  background: #d0606c;
}
.ub-compare strong {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.ub-compare small {
  color: var(--ub-muted);
  font-size: 11px;
}
@media (max-width: 620px) {
  .unbound-r2 .retest-item {
    grid-template-columns: 1fr;
  }
  .ub-compare {
    grid-row: auto;
  }
  .unbound-r2 .retest-actions {
    grid-column: 1;
  }
  .unbound-r2 .score-input {
    max-width: 100%;
    font-size: 16px;
  }
}
</style>
