<template>
  <div class="ub-page ub-page--narrow ub-arrive retest-page">
    <header class="ub-page-head page-head-block">
      <h1 class="ub-title">二刷 / 重测</h1>
      <p class="ub-subtitle">已有一刷记录的套卷在这里进入二刷，对比两次分数，看进步。</p>
    </header>

    <section class="ub-card">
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
            avgDelta === null
              ? '暂无对比'
              : (avgDelta >= 0 ? '+' : '') + avgDelta.toFixed(1) + ' 分'
          }}</strong>
        </div>
      </div>
      <p class="hint ub-text-faint">平均变化只按同时有一刷、二刷分数的套卷算。</p>
    </section>

    <section class="ub-card">
      <p v-if="loading" class="ub-empty"><span class="ub-spinner" aria-hidden="true"></span>加载中…</p>
      <p v-else-if="!groups.length" class="ub-empty">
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
              <span v-if="g.second" class="delta" :class="deltaClass(g.delta)">
                {{ g.delta >= 0 ? '▲ +' : '▼ ' }}{{ g.delta.toFixed(1) }} 分
              </span>
            </div>
          </div>
          <div v-if="g.second" class="compare-bars" aria-label="同一套卷两次分数对比">
            <div><span>一刷</span><i :style="{ width: Math.max(0, Number(g.first.score)) / Math.max(1, Number(g.first.score), Number(g.second.score)) * 100 + '%' }"></i><strong>{{ fmtScore(g.first.score) }}</strong></div>
            <div><span>二刷</span><i :class="{ decreased: g.delta < 0 }" :style="{ width: Math.max(0, Number(g.second.score)) / Math.max(1, Number(g.first.score), Number(g.second.score)) * 100 + '%' }"></i><strong>{{ fmtScore(g.second.score) }}</strong></div>
            <small>以本套卷两次较高分为图示上限，非满分比例</small>
          </div>
          <div class="retest-actions">
            <template v-if="!g.second">
              <template v-if="editingKey === g.key">
                <input
                  v-model.number="retestScore"
                  type="number"
                  min="0"
                  max="1000"
                  step="0.5"
                  class="score-input ub-input"
                  placeholder="二刷分数"
                  aria-label="二刷分数"
                />
                <button
                  class="ub-btn ub-btn--primary"
                  :disabled="retestScore === null || retestScore === '' || busy"
                  @click="saveRetest(g)"
                >
                  保存二刷
                </button>
                <button class="ub-btn ub-btn--ghost" @click="editingKey = null">取消</button>
              </template>
              <button v-else class="ub-btn ub-btn--primary" @click="startRetest(g)">进入二刷</button>
            </template>
            <button v-else class="ub-btn ub-btn--danger-ghost" :disabled="busy" @click="removeRetest(g)">
              删除二刷重记
            </button>
          </div>
        </li>
      </ul>
      <p v-if="error" class="ub-alert ub-alert--danger form-error">{{ error }}</p>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'

const { toast } = useToast()

const records = ref([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const editingKey = ref(null)
const retestScore = ref(null)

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
    .filter((g) => g.first)
    .sort((a, b) => b.year - a.year || a.subject.localeCompare(b.subject))
    .map((g) => ({ ...g, delta: g.second ? Number(g.second.score) - Number(g.first.score) : null }))
})
const doneCount = computed(() => groups.value.filter((g) => g.second).length)
const avgDelta = computed(() => {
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

async function saveRetest(g) {
  if (retestScore.value === null || retestScore.value === '' || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/paper-scores', {
      year: g.year,
      subject: g.subject,
      score: Number(retestScore.value),
      attempt: 2,
    })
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
  busy.value = true
  try {
    await http.del(`/v3/paper-scores/${g.second.id}`)
    records.value = records.value.filter((r) => r.id !== g.second.id)
    toast('二刷已删除，可重新记录')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

async function load() {
  loading.value = true
  try {
    records.value = await http.get('/v3/paper-scores')
  } catch (e) {
    error.value = e.message || '加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.retest-page {
  max-width: 860px;
  margin: 0 auto;
  padding: 20px 16px 80px;
}
.page-head-block h1 {
  font-size: 22px;
  margin: 0 0 4px;
  color: var(--ub-ink);
}
.page-head-block .sub {
  margin: 0 0 16px;
  color: var(--ub-sub);
  font-size: 14px;
}
.ub-card {
  background: var(--ub-surface);
  border: 1px solid var(--ub-blue-soft);
  border-radius: 16px;
  padding: 18px;
  margin-bottom: 16px;
  box-shadow: 0 8px 24px var(--ub-blue-soft);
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
  color: var(--ub-sub);
}
.summary-item strong {
  font-size: 18px;
  color: var(--ub-ink);
}
.hint {
  font-size: 12px;
  color: var(--ub-faint);
  margin: 10px 0 0;
}
.ub-empty {
  color: var(--ub-faint);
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
  border: 1px solid var(--ub-blue-soft);
  border-radius: 12px;
  padding: 14px;
  background: var(--ub-surface);
}
.retest-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--ub-ink);
}
.retest-scores {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 6px;
  font-size: 14px;
  color: var(--ub-sub);
}
.retest-scores strong {
  color: var(--ub-ink);
}
.todo {
  color: var(--ub-faint);
}
.delta {
  font-weight: 700;
}
.delta.up {
  color: var(--ub-success);
}
.delta.down {
  color: var(--ub-danger);
}
.delta.flat {
  color: var(--ub-sub);
}
.retest-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.score-input {
  width: 110px;
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 14px;
  background: var(--ub-surface);
  color: var(--ub-ink);
}
.ub-btn--primary {
  background: linear-gradient(135deg, var(--ub-blue), var(--ub-blue));
  color: var(--ub-surface);
  border: none;
  border-radius: 10px;
  padding: 8px 16px;
  font-size: 14px;
  cursor: pointer;
}
.ub-btn--primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ub-btn--ghost {
  background: var(--ub-surface);
  color: var(--ub-blue);
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 7px 12px;
  font-size: 13px;
  cursor: pointer;
}
.ub-btn--danger-ghost {
  background: var(--ub-surface);
  color: var(--ub-danger);
  border: 1px solid var(--ub-danger);
  border-radius: 8px;
  padding: 7px 12px;
  font-size: 13px;
  cursor: pointer;
}
.form-error {
  color: var(--ub-danger);
  font-size: 13px;
  margin: 12px 0 0;
}
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.retest-page {
  max-width: 860px;
}
.page-head-block {
  display: block;
}
.page-head-block .ub-title {
  font-size: var(--ub-text-display);
}
.compare-bars {
  grid-column: 1 / -1;
  display: grid;
  gap: 7px;
  min-width: 0;
}
.compare-bars > div {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 48px;
  gap: var(--ub-space-2);
  align-items: center;
  font-size: var(--ub-text-caption);
  min-width: 0;
}
.compare-bars i {
  display: block;
  min-height: 8px;
  border-radius: var(--ub-radius-pill);
  background: var(--ub-faint);
  transition: width var(--ub-duration-progress) var(--ub-ease-out);
}
.compare-bars > div:nth-child(2) i {
  background: var(--ub-success);
}
.compare-bars > div:nth-child(2) i.decreased {
  background: var(--ub-danger);
}
.compare-bars strong {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.compare-bars small {
  color: var(--ub-sub);
  font-size: 11px;
}
</style>
