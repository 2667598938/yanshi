<template>
  <div class="ub-page ub-page--narrow ub-arrive papers-page">
    <header class="ub-page-head page-head-block">
      <h1 class="ub-title">历年真题套卷</h1>
      <p class="ub-subtitle">点击矩阵格子记录得分，同一格一刷 / 二刷分开记，分数曲线只按真实记录画。</p>
    </header>

    <section class="ub-card">
      <div class="summary-row">
        <div class="summary-item">
          <span class="summary-label">已记套卷</span>
          <strong>{{ records.length }} 套</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">一刷均分</span>
          <strong>{{ avgAttempt1 === null ? '暂无记录' : avgAttempt1.toFixed(1) + ' 分' }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">二刷均分</span>
          <strong>{{ avgAttempt2 === null ? '暂无记录' : avgAttempt2.toFixed(1) + ' 分' }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">全部均分</span>
          <strong>{{ avgAll === null ? '暂无记录' : avgAll.toFixed(1) + ' 分' }}</strong>
        </div>
      </div>
      <p class="hint ub-text-faint">均分只按真实记录算，没有记录时不显示演示分数。</p>
    </section>

    <section class="ub-card">
      <div class="list-head">
        <h2>套卷矩阵</h2>
        <select class="ub-select" v-model="filterSubject" aria-label="按科目筛选">
          <option value="">全部科目</option>
          <option v-for="name in subjectNames" :key="name" :value="name">{{ name }}</option>
        </select>
      </div>
      <p v-if="loading" class="ub-empty"><span class="ub-spinner" aria-hidden="true"></span>加载中…</p>
      <p v-else-if="!matrixYears.length" class="ub-empty">
        还没有套卷得分记录，在下方表单记第一套吧。
      </p>
      <div v-else class="matrix-wrap">
        <table class="matrix">
          <thead>
            <tr>
              <th>年份 \ 科目</th>
              <th v-for="subject in matrixSubjects" :key="subject">{{ subject }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="year in matrixYears" :key="year">
              <th>{{ year }} 年</th>
              <td
                v-for="subject in matrixSubjects"
                :key="subject"
                :class="{ selected: form.year === year && form.subject === subject }"
                tabindex="0"
                :aria-label="`${year} 年 ${subject}，编辑得分`"
                @keydown.enter.self.prevent="pickCell(year, subject)"
                @keydown.space.self.prevent="pickCell(year, subject)"
                @click="pickCell(year, subject)"
              >
                <span v-if="cellScore(year, subject, 1) !== null" class="score a1"
                  >一刷 {{ fmtScore(cellScore(year, subject, 1)) }}</span
                >
                <span v-if="cellScore(year, subject, 2) !== null" class="score a2"
                  >二刷 {{ fmtScore(cellScore(year, subject, 2)) }}</span
                >
                <span
                  v-if="
                    cellScore(year, subject, 1) === null && cellScore(year, subject, 2) === null
                  "
                  class="dash"
                  >—</span
                >
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="ub-card">
      <h2>记录得分</h2>
      <div class="form-grid">
        <label class="ub-field"
          ><span>年份</span>
          <input class="ub-input" v-model.number="form.year" type="number" min="1900" max="2100" />
        </label>
        <label class="ub-field"
          ><span>科目</span>
          <input class="ub-input"
            v-model="form.subject"
            type="text"
            list="paper-subjects"
            maxlength="100"
            placeholder="例如：数学"
          />
          <datalist id="paper-subjects">
            <option v-for="name in subjectNames" :key="name" :value="name" />
          </datalist>
        </label>
        <label class="ub-field"
          ><span>分数</span>
          <input class="ub-input"
            v-model.number="form.score"
            type="number"
            min="0"
            max="1000"
            step="0.5"
            placeholder="例如：120"
          />
        </label>
        <label class="ub-field"
          ><span>刷次</span>
          <select class="ub-select" v-model.number="form.attempt">
            <option :value="1">一刷</option>
            <option :value="2">二刷</option>
          </select>
        </label>
      </div>
      <div class="form-actions">
        <button class="ub-btn ub-btn--primary" :disabled="!canSubmit || busy" @click="saveScore">
          保存得分
        </button>
      </div>
      <p v-if="error" class="ub-alert ub-alert--danger form-error">{{ error }}</p>
      <ul v-if="records.length" class="record-list">
        <li v-for="row in sortedRecords" :key="row.id">
          <span
            >{{ row.year }} 年 · {{ row.subject }} · {{ row.attempt === 1 ? '一刷' : '二刷' }} ·
            {{ fmtScore(row.score) }} 分</span
          >
          <button class="ub-btn ub-btn--danger-ghost" :disabled="busy" @click="removeScore(row)">删除重记</button>
        </li>
      </ul>
    </section>

    <section class="ub-card">
      <h2>分数趋势{{ filterSubject ? `（${filterSubject}）` : '（各科当年均分）' }}</h2>
      <p v-if="!trendSeries[0].points.length && !trendSeries[1].points.length" class="ub-empty">
        暂无可绘制的趋势数据，先记录得分。
      </p>
      <svg v-else class="trend" viewBox="0 0 560 220" role="img" aria-label="分数趋势折线图">
        <line x1="40" y1="10" x2="40" y2="190" stroke="var(--ub-border)" />
        <line x1="40" y1="190" x2="550" y2="190" stroke="var(--ub-border)" />
        <text x="8" y="20" class="axis-label">{{ yMax }}</text>
        <text x="8" y="195" class="axis-label">0</text>
        <g v-for="series in trendSeries" :key="series.attempt">
          <polyline
            class="trend-line"
            pathLength="1"
            :points="series.points"
            fill="none"
            :stroke="series.color"
            stroke-width="2.5"
            stroke-linejoin="round"
            stroke-linecap="round"
          />
          <circle
            v-for="p in series.dots"
            :key="p.x + '-' + p.y"
            :cx="p.x"
            :cy="p.y"
            r="4"
            :fill="series.color"
          >
            <title>{{ p.label }}</title>
          </circle>
        </g>
        <text
          v-for="x in trendXLabels"
          :key="x.year"
          :x="x.x"
          y="208"
          text-anchor="middle"
          class="axis-label"
        >
          {{ x.year }}
        </text>
      </svg>
      <p class="legend">
        <span class="legend-a1">— 一刷</span> <span class="legend-a2">— 二刷</span>
      </p>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'
import { DEFAULT_SUBJECTS } from '../data/subjects'

const { toast } = useToast()
const subjectNames = DEFAULT_SUBJECTS.map((s) => s.name)

const records = ref([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const filterSubject = ref('')
const currentYear = new Date().getFullYear()
const form = ref({ year: currentYear, subject: '', score: null, attempt: 1 })

const canSubmit = computed(
  () =>
    form.value.year >= 1900 &&
    form.value.year <= 2100 &&
    form.value.subject.trim() &&
    form.value.score !== null &&
    form.value.score !== '' &&
    Number(form.value.score) >= 0 &&
    Number(form.value.score) <= 1000,
)

const filteredRecords = computed(() =>
  filterSubject.value
    ? records.value.filter((r) => r.subject === filterSubject.value)
    : records.value,
)

const matrixYears = computed(() => {
  const years = new Set(records.value.map((r) => r.year))
  if (form.value.year) years.add(form.value.year)
  return [...years].sort((a, b) => b - a)
})
const matrixSubjects = computed(() => {
  const subjects = new Set(records.value.map((r) => r.subject))
  if (form.value.subject.trim()) subjects.add(form.value.subject.trim())
  return [...subjects].sort()
})
const sortedRecords = computed(() =>
  [...filteredRecords.value].sort(
    (a, b) => b.year - a.year || a.subject.localeCompare(b.subject) || a.attempt - b.attempt,
  ),
)

function avgOf(rows) {
  if (!rows.length) return null
  return rows.reduce((sum, r) => sum + Number(r.score), 0) / rows.length
}
const avgAttempt1 = computed(() => avgOf(filteredRecords.value.filter((r) => r.attempt === 1)))
const avgAttempt2 = computed(() => avgOf(filteredRecords.value.filter((r) => r.attempt === 2)))
const avgAll = computed(() => avgOf(filteredRecords.value))

function cellScore(year, subject, attempt) {
  const row = records.value.find(
    (r) => r.year === year && r.subject === subject && r.attempt === attempt,
  )
  return row ? Number(row.score) : null
}
function fmtScore(score) {
  return Number.isInteger(score) ? String(score) : score.toFixed(1)
}

function pickCell(year, subject) {
  form.value.year = year
  form.value.subject = subject
  // 该格已有的一刷未记二刷时，默认记二刷；否则默认一刷
  form.value.attempt =
    cellScore(year, subject, 1) !== null && cellScore(year, subject, 2) === null ? 2 : 1
}

// ---- 趋势图：手写 SVG，按年取均分（筛选科目时只取该科目）----
const yMax = computed(() => {
  const max = Math.max(0, ...filteredRecords.value.map((r) => Number(r.score)))
  return max <= 0 ? 100 : Math.ceil(max / 50) * 50
})
const trendYears = computed(() =>
  [...new Set(filteredRecords.value.map((r) => r.year))].sort((a, b) => a - b),
)
const trendXLabels = computed(() => {
  const years = trendYears.value
  if (years.length <= 1) return years.map((y) => ({ year: y, x: 290 }))
  return years.map((y, i) => ({ year: y, x: 40 + (i / (years.length - 1)) * 510 }))
})
function seriesFor(attempt, color) {
  const years = trendYears.value
  const dots = years
    .map((year, i) => {
      const rows = filteredRecords.value.filter((r) => r.year === year && r.attempt === attempt)
      if (!rows.length) return null
      const avg = rows.reduce((s, r) => s + Number(r.score), 0) / rows.length
      const x = years.length <= 1 ? 290 : 40 + (i / (years.length - 1)) * 510
      const y = 190 - (avg / yMax.value) * 180
      return { x, y, label: `${year} 年${attempt === 1 ? '一刷' : '二刷'}均分 ${avg.toFixed(1)}` }
    })
    .filter(Boolean)
  return {
    attempt,
    color,
    dots,
    points: dots.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' '),
  }
}
const trendSeries = computed(() => [seriesFor(1, '#2866ce'), seriesFor(2, '#177245')])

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

async function saveScore() {
  if (!canSubmit.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/paper-scores', {
      year: Number(form.value.year),
      subject: form.value.subject.trim(),
      score: Number(form.value.score),
      attempt: Number(form.value.attempt),
    })
    records.value.push(row)
    form.value.score = null
    toast('得分已记录')
  } catch (e) {
    error.value = e.message || '保存失败'
  } finally {
    busy.value = false
  }
}

async function removeScore(row) {
  busy.value = true
  try {
    await http.del(`/v3/paper-scores/${row.id}`)
    records.value = records.value.filter((r) => r.id !== row.id)
    toast('已删除，可重新记录')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.papers-page {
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
.ub-card h2 {
  font-size: 16px;
  margin: 0 0 12px;
  color: var(--ub-link);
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
.list-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
}
.list-head h2 {
  margin: 0;
}
.list-head select,
.ub-field input,
.ub-field select {
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 14px;
  background: var(--ub-surface);
  color: var(--ub-ink);
}
.ub-empty {
  color: var(--ub-faint);
  font-size: 14px;
  text-align: center;
  padding: 24px 0;
  margin: 0;
}
.matrix-wrap {
  overflow-x: auto;
  margin-top: 12px;
}
.matrix {
  border-collapse: collapse;
  width: 100%;
  min-width: 480px;
  font-size: 13px;
}
.matrix th,
.matrix td {
  border: 1px solid var(--ub-blue-soft);
  padding: 8px 10px;
  text-align: center;
}
.matrix thead th {
  background: var(--ub-surface);
  color: var(--ub-link);
}
.matrix tbody th {
  background: var(--ub-surface);
  color: var(--ub-sub);
  white-space: nowrap;
}
.matrix td {
  cursor: pointer;
  background: var(--ub-surface);
}
.matrix td:hover {
  background: var(--ub-surface);
}
.matrix td.selected {
  outline: 2px solid var(--ub-blue);
  outline-offset: -2px;
}
.score {
  display: block;
  white-space: nowrap;
}
.score.a1 {
  color: var(--ub-blue);
  font-weight: 600;
}
.score.a2 {
  color: var(--ub-success);
  font-weight: 600;
}
.dash {
  color: var(--ub-border);
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
}
.ub-field {
  display: block;
}
.ub-field > span {
  display: block;
  font-size: 13px;
  color: var(--ub-sub);
  margin-bottom: 4px;
}
.ub-field input,
.ub-field select {
  width: 100%;
  box-sizing: border-box;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.ub-btn--primary {
  background: linear-gradient(135deg, var(--ub-blue), var(--ub-blue));
  color: var(--ub-surface);
  border: none;
  border-radius: 10px;
  padding: 9px 20px;
  font-size: 14px;
  cursor: pointer;
}
.ub-btn--primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ub-btn--danger-ghost {
  background: var(--ub-surface);
  color: var(--ub-danger);
  border: 1px solid var(--ub-danger);
  border-radius: 8px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}
.form-error {
  color: var(--ub-danger);
  font-size: 13px;
  margin: 8px 0 0;
}
.record-list {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.record-list li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-size: 14px;
  border-top: 1px solid var(--ub-blue-soft);
  padding-top: 8px;
}
.trend {
  width: 100%;
  height: auto;
  display: block;
  margin-top: 8px;
}
.axis-label {
  font-size: 11px;
  fill: var(--ub-sub);
}
.legend {
  font-size: 13px;
  color: var(--ub-sub);
  margin: 8px 0 0;
}
.legend-a1 {
  color: var(--ub-blue);
  font-weight: 600;
  margin-right: 16px;
}
.legend-a2 {
  color: var(--ub-success);
  font-weight: 600;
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

.papers-page {
  max-width: 860px;
}
.page-head-block {
  display: block;
}
.page-head-block .ub-title {
  font-size: var(--ub-text-display);
}
.list-head .ub-select {
  width: auto;
  flex: 0 1 220px;
}
.matrix td:focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: -2px;
}
.trend-line {
  stroke-dasharray: 1;
  animation: trend-draw var(--ub-duration-progress) var(--ub-ease-out) both;
}
@keyframes trend-draw {
  from { stroke-dashoffset: 1; }
  to { stroke-dashoffset: 0; }
}
</style>
