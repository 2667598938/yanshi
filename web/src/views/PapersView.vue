<template>
  <div class="page papers-page">
    <header class="page-head">
      <h1>历年真题套卷</h1>
      <p class="sub">点击矩阵格子记录得分，同一格一刷 / 二刷分开记，分数曲线只按真实记录画。</p>
    </header>

    <section class="glass-card">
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
      <p class="hint">均分只按真实记录算，没有记录时不显示演示分数。</p>
    </section>

    <section class="glass-card">
      <div class="list-head">
        <h2>套卷矩阵</h2>
        <select v-model="filterSubject" aria-label="按科目筛选">
          <option value="">全部科目</option>
          <option v-for="name in subjectNames" :key="name" :value="name">{{ name }}</option>
        </select>
      </div>
      <p v-if="loading" class="empty">加载中…</p>
      <p v-else-if="!matrixYears.length" class="empty">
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

    <section class="glass-card">
      <h2>记录得分</h2>
      <div class="form-grid">
        <label class="field"
          ><span>年份</span>
          <input v-model.number="form.year" type="number" min="1900" max="2100" />
        </label>
        <label class="field"
          ><span>科目</span>
          <input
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
        <label class="field"
          ><span>分数</span>
          <input
            v-model.number="form.score"
            type="number"
            min="0"
            max="1000"
            step="0.5"
            placeholder="例如：120"
          />
        </label>
        <label class="field"
          ><span>刷次</span>
          <select v-model.number="form.attempt">
            <option :value="1">一刷</option>
            <option :value="2">二刷</option>
          </select>
        </label>
      </div>
      <div class="form-actions">
        <button class="btn-primary" :disabled="!canSubmit || busy" @click="saveScore">
          保存得分
        </button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <ul v-if="records.length" class="record-list">
        <li v-for="row in sortedRecords" :key="row.id">
          <span
            >{{ row.year }} 年 · {{ row.subject }} · {{ row.attempt === 1 ? '一刷' : '二刷' }} ·
            {{ fmtScore(row.score) }} 分</span
          >
          <button class="btn-danger" :disabled="busy" @click="removeScore(row)">删除重记</button>
        </li>
      </ul>
    </section>

    <section class="glass-card">
      <h2>分数趋势{{ filterSubject ? `（${filterSubject}）` : '（各科当年均分）' }}</h2>
      <p v-if="!trendSeries[0].points.length && !trendSeries[1].points.length" class="empty">
        暂无可绘制的趋势数据，先记录得分。
      </p>
      <svg v-else class="trend" viewBox="0 0 560 220" role="img" aria-label="分数趋势折线图">
        <line x1="40" y1="10" x2="40" y2="190" stroke="#c7d2fe" />
        <line x1="40" y1="190" x2="550" y2="190" stroke="#c7d2fe" />
        <text x="8" y="20" class="axis-label">{{ yMax }}</text>
        <text x="8" y="195" class="axis-label">0</text>
        <g v-for="series in trendSeries" :key="series.attempt">
          <polyline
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
const trendSeries = computed(() => [seriesFor(1, '#4f46e5'), seriesFor(2, '#059669')])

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
.glass-card h2 {
  font-size: 16px;
  margin: 0 0 12px;
  color: #312e81;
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
.field input,
.field select {
  border: 1px solid #c7d2fe;
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 14px;
  background: #fff;
  color: #1e293b;
}
.empty {
  color: #94a3b8;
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
  border: 1px solid #e0e7ff;
  padding: 8px 10px;
  text-align: center;
}
.matrix thead th {
  background: #eef2ff;
  color: #312e81;
}
.matrix tbody th {
  background: #f8fafc;
  color: #475569;
  white-space: nowrap;
}
.matrix td {
  cursor: pointer;
  background: #fff;
}
.matrix td:hover {
  background: #eef2ff;
}
.matrix td.selected {
  outline: 2px solid #4f46e5;
  outline-offset: -2px;
}
.score {
  display: block;
  white-space: nowrap;
}
.score.a1 {
  color: #4f46e5;
  font-weight: 600;
}
.score.a2 {
  color: #059669;
  font-weight: 600;
}
.dash {
  color: #cbd5e1;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
}
.field {
  display: block;
}
.field > span {
  display: block;
  font-size: 13px;
  color: #475569;
  margin-bottom: 4px;
}
.field input,
.field select {
  width: 100%;
  box-sizing: border-box;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
.btn-primary {
  background: linear-gradient(135deg, #4f46e5, #8b5cf6);
  color: #fff;
  border: none;
  border-radius: 10px;
  padding: 9px 20px;
  font-size: 14px;
  cursor: pointer;
}
.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-danger {
  background: #fff;
  color: #dc2626;
  border: 1px solid #fecaca;
  border-radius: 8px;
  padding: 4px 10px;
  font-size: 12px;
  cursor: pointer;
}
.error {
  color: #dc2626;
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
  border-top: 1px solid #e0e7ff;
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
  fill: #64748b;
}
.legend {
  font-size: 13px;
  color: #475569;
  margin: 8px 0 0;
}
.legend-a1 {
  color: #4f46e5;
  font-weight: 600;
  margin-right: 16px;
}
.legend-a2 {
  color: #059669;
  font-weight: 600;
}
</style>
