<template>
  <div class="page papers-page unbound-r2">
    <header class="page-head">
      <h1>真题与模考</h1>
      <p class="sub">按年份和刷次记录成绩，复盘每次失分。</p>
    </header>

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
            ref="scoreInput"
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
          <input
            v-model.number="form.attempt"
            aria-label="刷次"
            type="number"
            min="1"
            :max="maxAttempt"
            step="1"
          />
        </label>
        <label class="field"
          ><span>满分（选填）</span>
          <input
            v-model.number="form.total"
            aria-label="满分"
            type="number"
            min="1"
            max="1000"
            placeholder="如 150"
          />
        </label>
        <label class="field"
          ><span>用时（分钟）</span>
          <input
            v-model.number="form.elapsed"
            aria-label="用时"
            :disabled="linkMock"
            type="number"
            min="1"
            max="1440"
            placeholder="选填"
          />
        </label>
      </div>
      <label v-if="availableMock" class="hint">
        <input v-model="linkMock" type="checkbox" aria-label="关联本次模考" :disabled="busy" />
        关联本次模考，按已同步的净用时录分。未勾选时使用手填分钟数。
      </label>
      <details class="extras">
        <summary>补充失分原因与知识点{{ form.point || form.reason ? '（已填写）' : '' }}</summary>
        <div class="form-grid">
          <label class="field"
            ><span>薄弱知识点</span>
            <input
              v-model.trim="form.point"
              aria-label="薄弱知识点"
              maxlength="100"
              placeholder="如 定积分换元"
            />
          </label>
          <label class="field"
            ><span>主要错因</span>
            <select v-model="form.reason" aria-label="主要错因">
              <option value="">暂不标记</option>
              <option v-for="reason in MISTAKE_REASONS" :key="reason.id" :value="reason.id">
                {{ reason.name }}
              </option>
            </select>
          </label>
        </div>
      </details>
      <p v-if="!validScale" role="alert" class="error">
        满分须为 1 至 1000 的整数，得分不能超过满分。
      </p>
      <p v-if="!validTime" role="alert" class="error">用时须为 1 至 1440 的整数分钟。</p>
      <div class="form-actions">
        <button
          class="btn btn-outline"
          :disabled="!mockSubject || !validYear || busy"
          @click="startMock"
        >
          去模考 · 180 分钟
        </button>
        <button
          class="btn-primary"
          :disabled="!canSubmit || busy || historyStatus !== 'ready'"
          @click="saveScore"
        >
          保存得分
        </button>
      </div>
      <p v-if="!mockSubject" class="hint">选择已启用的科目可进入模考。其他科目可直接录分。</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </section>

    <StrictExam :subject="form.subject" :year="form.year" :valid="validYear" />
    <WeakChapterReview v-if="historyStatus === 'ready'" :key="records.length" :records="records" />
    <section v-if="historyStatus === 'ready' && records.length" class="glass-card">
      <div class="summary-row">
        <div class="summary-item">
          <span class="summary-label">已录套卷</span>
          <strong>{{ distinctPapers }} 套</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">一刷均分</span>
          <strong>{{ summaryScore(avgAttempt1) }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">二刷均分</span>
          <strong>{{ summaryScore(avgAttempt2) }}</strong>
        </div>
        <div class="summary-item">
          <span class="summary-label">全部均分</span>
          <strong>{{ summaryScore(avgAll) }}</strong>
        </div>
      </div>
      <p v-if="multipleSubjects" class="hint">选择一门科目查看原始得分的均值和趋势。</p>
      <p v-else-if="!uniformScale" class="hint">
        满分口径不同，原始分不合并。可在记录中查看各次得分率。
      </p>
      <div v-if="points.length" class="paper-points">
        <h3>薄弱知识点</h3>
        <span v-for="point in points.slice(0, 5)" :key="point.key"
          >{{ point.subject }} · {{ point.name }} × {{ point.count }}</span
        >
        <p class="hint">按本次筛选范围内的标记次数排序，可从下方记录收录错题。</p>
      </div>
    </section>

    <p v-if="historyStatus === 'ready' && !records.length" class="empty-paper">
      暂无记录。重做同一套题时，将刷次加一即可对比成绩。
    </p>
    <section v-else class="glass-card">
      <div class="list-head">
        <h2>按年份查看</h2>
        <select
          v-model="filterSubject"
          aria-label="按科目筛选"
          :disabled="historyStatus !== 'ready'"
        >
          <option value="">全部科目</option>
          <option v-for="name in filterSubjects" :key="name" :value="name">{{ name }}</option>
        </select>
      </div>
      <p v-if="historyStatus === 'loading'" class="empty" role="status">加载中…</p>
      <div v-else-if="historyStatus === 'failed'">
        <p class="error" role="alert">历史得分加载失败。重新加载后可保存得分。</p>
        <button class="btn-primary" @click="load">重试加载</button>
      </div>
      <p v-else-if="!matrixYears.length" class="empty">
        还没有套卷得分记录，在上方表单记第一套吧。
      </p>
      <p v-else class="hint">点选年份和科目对应的格子，自动填入下一刷的卷面信息。</p>
      <div v-if="historyStatus === 'ready' && matrixYears.length" class="matrix-wrap">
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
                tabindex="0"
                role="button"
                :aria-label="year + ' 年' + subject + '，填入下一次成绩'"
                :class="{ selected: form.year === year && form.subject === subject }"
                @click="selectPaper(year, subject)"
                @keydown.enter.prevent="selectPaper(year, subject)"
                @keydown.space.prevent="selectPaper(year, subject)"
              >
                <span
                  v-for="row in cellScores(year, subject)"
                  :key="row.id"
                  class="score"
                  :style="{ color: attemptColor(row.attempt) }"
                  >{{ attemptLabel(row.attempt) }} {{ fmtScore(row.score) }}</span
                >
                <span v-if="!cellScores(year, subject).length" class="dash">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="records.length" class="glass-card">
      <h2>录分记录</h2>
      <ul class="record-list">
        <li v-for="row in sortedRecords" :key="row.id">
          <span
            >{{ row.year }} 年 · {{ row.subject }} · {{ attemptLabel(row.attempt) }} ·
            {{ fmtScore(row.score) }} 分
            <strong v-if="row.total_score">
              / {{ row.total_score }} · {{ scoreRate(row).toFixed(1) }}%</strong
            >
            <small v-if="row.elapsed_min">
              · {{ row.mock_session_id ? '录分时净用时 ' : '' }}{{ row.elapsed_min }} 分钟
            </small>
            <small class="paper-feedback">{{
              [row.weak_point, REASON_MAP[row.error_reason]?.name].filter(Boolean).join(' · ')
            }}</small>
          </span>
          <button
            type="button"
            class="btn btn-outline"
            :disabled="busy"
            @click="recordMistake(row)"
          >
            记错题
          </button>
          <button class="btn-danger" :disabled="busy" @click="removeScore(row)">删除重记</button>
        </li>
      </ul>
    </section>

    <section v-if="historyStatus === 'ready' && records.length" class="glass-card">
      <h2>历年得分趋势{{ filterSubject ? `（${filterSubject}）` : '' }}</h2>
      <p v-if="multipleSubjects" class="empty">选择一门科目查看趋势。</p>
      <p v-else-if="!uniformScale" class="empty">满分口径不同，暂不绘制原始分趋势。</p>
      <p v-else-if="!trendSeries.length" class="empty">暂无可绘制的趋势数据，先记录得分。</p>
      <svg v-else class="trend" viewBox="0 0 560 220" role="img" aria-label="分数趋势折线图">
        <line x1="40" y1="10" x2="40" y2="190" stroke="#c7d2fe" />
        <line x1="40" y1="190" x2="550" y2="190" stroke="#c7d2fe" />
        <text x="8" y="20" class="axis-label">{{ yMax }}</text>
        <text x="8" y="195" class="axis-label">0</text>
        <g v-for="series in trendSeries" :key="series.attempt">
          <polyline
            class="ub-trend-line"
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
      <p v-if="trendSeries.length" class="legend">
        <span v-for="series in trendSeries" :key="series.attempt" :style="{ color: series.color }"
          >— {{ attemptLabel(series.attempt) }}</span
        >
      </p>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { http } from '../../../platform/http/client'
import { loadPaperScores } from '../api/paperScores'
import StrictExam from '../components/StrictExam.vue'
import WeakChapterReview from '../components/WeakChapterReview.vue'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { useToast } from '../../../shared/composables/useToast'
import { MISTAKE_REASONS, REASON_MAP } from '../data/subjects'
import { useSubjectsStore } from '../stores/subjects'
import { useRouter } from 'vue-router'
import { pointSummary, sameScale, scoreRate } from '../utils/paperAnalysis'
import { preparePaperMistake } from '../utils/paperDraft'

const { toast } = useToast()
const subjects = useSubjectsStore()
const router = useRouter()
const subjectNames = computed(() => subjects.active.map((s) => s.name))
const query = router?.currentRoute.value.query || {}

const records = ref([])
const historyStatus = ref('loading')
const busy = ref(false)
const error = ref('')
const filterSubject = ref('')
const currentYear = new Date().getFullYear()
const maxAttempt = 2_147_483_647
const attemptColors = ['#4f46e5', '#059669', '#a16207', '#9d174d', '#0369a1']
const form = ref({
  year: currentYear,
  subject: '',
  score: null,
  attempt: 1,
  total: '',
  elapsed: '',
  point: '',
  reason: '',
})
const mockSubject = computed(() => {
  const matches = subjects.active.filter((s) => s.name === form.value.subject.trim())
  return matches.length === 1 ? matches[0] : null
})
const linkMock = ref(false)
const availableMock = computed(() => {
  const key = query.mockSessionId
  return query.mode === 'mock' && typeof key === 'string' && key.length > 0 && key.length <= 500 &&
    !!mockSubject.value && mockSubject.value.id === query.subjectId &&
    (!query.paperYear || Number(query.paperYear) === form.value.year) &&
    !records.value.some((row) => row.mock_session_id === key)
})
watch(availableMock, (available) => {
  if (!available) linkMock.value = false
})
function startMock() {
  if (!mockSubject.value || !validYear.value) return
  router.push({
    path: '/focus',
    query: {
      mode: 'mock',
      subjectId: mockSubject.value.id,
      paperYear: String(form.value.year),
      content: form.value.year + ' 年真题模考',
    },
  })
}
function recordMistake(row) {
  preparePaperMistake(row)
  router.push({ path: '/mistake/edit', query: { paper: String(row.id) } })
}
function optionalInt(value, max) {
  return value === '' || (Number.isInteger(value) && value >= 1 && value <= max)
}
const validScale = computed(
  () =>
    optionalInt(form.value.total, 1000) &&
    (form.value.total === '' || form.value.score <= form.value.total),
)
const validTime = computed(() => linkMock.value || optionalInt(form.value.elapsed, 1440))
const validYear = computed(
  () => Number.isInteger(form.value.year) && form.value.year >= 1900 && form.value.year <= 2100,
)
let viewActive = true
onBeforeUnmount(() => {
  viewActive = false
})

const canSubmit = computed(
  () =>
    validYear.value &&
    validScale.value &&
    validTime.value &&
    form.value.subject.trim() &&
    form.value.score !== null &&
    form.value.score !== '' &&
    Number(form.value.score) >= 0 &&
    Number(form.value.score) <= 1000 &&
    Number.isInteger(form.value.attempt) &&
    form.value.attempt >= 1 &&
    form.value.attempt <= maxAttempt,
)

const filteredRecords = computed(() =>
  filterSubject.value
    ? records.value.filter((r) => r.subject === filterSubject.value)
    : records.value,
)
const filterSubjects = computed(() =>
  [...new Set([...subjectNames.value, ...records.value.map((row) => row.subject)])].sort(),
)
const multipleSubjects = computed(
  () => new Set(filteredRecords.value.map((row) => row.subject)).size > 1,
)

const uniformScale = computed(() => sameScale(filteredRecords.value))
const points = computed(() => pointSummary(filteredRecords.value))
const matrixYears = computed(() => {
  const years = new Set(filteredRecords.value.map((r) => r.year))
  if (
    Number.isInteger(form.value.year) &&
    form.value.year >= 1900 &&
    form.value.year <= 2100 &&
    form.value.subject.trim()
  )
    years.add(form.value.year)
  return [...years].sort((a, b) => b - a)
})
const matrixSubjects = computed(() => {
  if (filterSubject.value) return [filterSubject.value]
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
const distinctPapers = computed(
  () => new Set(filteredRecords.value.map((r) => `${r.year}|${r.subject}`)).size,
)
const avgAll = computed(() => avgOf(filteredRecords.value))

function summaryScore(score) {
  if (multipleSubjects.value) return '按科目查看'
  if (!uniformScale.value) return '满分不同'
  return score === null ? '暂无记录' : `${score.toFixed(1)} 分`
}

function cellScores(year, subject) {
  return records.value
    .filter((row) => row.year === year && row.subject === subject)
    .sort((a, b) => a.attempt - b.attempt)
}
function attemptLabel(attempt) {
  return ['一刷', '二刷'][attempt - 1] ?? `第 ${attempt} 次`
}
function attemptColor(attempt) {
  return attemptColors[(attempt - 1) % attemptColors.length]
}
function fmtScore(score) {
  return Number.isInteger(score) ? String(score) : score.toFixed(1)
}

const scoreInput = ref(null)
function selectPaper(year, subject) {
  pickCell(year, subject)
  scoreInput.value?.focus()
}
function pickCell(year, subject) {
  linkMock.value = false
  form.value.year = year
  form.value.subject = subject
  const last = cellScores(year, subject).at(-1)
  const latest = last?.attempt ?? 0
  Object.assign(form.value, {
    total: last?.total_score ?? '',
    score: null,
    elapsed: '',
    point: '',
    reason: '',
  })
  form.value.attempt = Math.min(maxAttempt, latest + 1)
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
function seriesFor(attempt) {
  const years = trendYears.value
  const dots = years
    .map((year, i) => {
      const rows = filteredRecords.value.filter((r) => r.year === year && r.attempt === attempt)
      if (!rows.length) return null
      const avg = rows.reduce((s, r) => s + Number(r.score), 0) / rows.length
      const x = years.length <= 1 ? 290 : 40 + (i / (years.length - 1)) * 510
      const y = 190 - (avg / yMax.value) * 180
      return { x, y, label: `${year} 年 · ${attemptLabel(attempt)} · ${avg.toFixed(1)} 分` }
    })
    .filter(Boolean)
  return {
    attempt,
    color: attemptColor(attempt),
    dots,
    points: dots.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' '),
  }
}
const trendSeries = computed(() =>
  multipleSubjects.value || !uniformScale.value
    ? []
    : [...new Set(filteredRecords.value.map((row) => row.attempt))]
        .sort((a, b) => a - b)
        .map(seriesFor),
)

async function load() {
  historyStatus.value = 'loading'
  try {
    const history = await loadPaperScores(() => viewActive)
    if (!history) return
    records.value = history
    const fromMock = subjects.active.find((s) => s.id === query.subjectId)
    if (fromMock && query.mode === 'mock') {
      const year = Number(query.paperYear)
      pickCell(
        Number.isInteger(year) && year >= 1900 && year <= 2100 ? year : currentYear,
        fromMock.name,
      )
      if (optionalInt(Number(query.elapsed), 1440)) form.value.elapsed = Number(query.elapsed)
    }
    historyStatus.value = 'ready'
  } catch {
    if (viewActive) historyStatus.value = 'failed'
  }
}

async function saveScore() {
  if (!canSubmit.value || busy.value || historyStatus.value !== 'ready') return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/paper-scores', {
      year: Number(form.value.year),
      subject: form.value.subject.trim(),
      score: Number(form.value.score),
      attempt: Number(form.value.attempt),
      ...(form.value.total ? { total_score: form.value.total } : {}),
      ...(linkMock.value && availableMock.value
        ? { mock_session_id: query.mockSessionId }
        : form.value.elapsed ? { elapsed_min: form.value.elapsed } : {}),
      ...(form.value.point ? { weak_point: form.value.point } : {}),
      ...(form.value.reason ? { error_reason: form.value.reason } : {}),
    })
    if (!viewActive) return
    records.value.push(row)
    if (filterSubject.value) filterSubject.value = row.subject
    pickCell(row.year, row.subject)
    toast('得分已记录')
  } catch (e) {
    error.value = e.message || '保存失败'
  } finally {
    busy.value = false
  }
}

async function removeScore(row) {
  if (busy.value || historyStatus.value !== 'ready') return
  busy.value = true
  try {
    if (
      !(await askConfirm(
        `删除 ${row.year} 年「${row.subject}」的第 ${row.attempt} 次得分？删除后需要重新录入。`,
        { danger: true, confirmLabel: '删除得分' },
      )) ||
      !viewActive
    )
      return
    await http.del(`/v3/paper-scores/${row.id}`)
    if (!viewActive) return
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
  max-width: 1160px;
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
  min-width: 0;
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
  font-weight: 600;
}
.dash {
  color: #cbd5e1;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.extras summary {
  color: var(--primary);
  font-size: 14px;
  padding: 12px 0;
  min-height: 44px;
  cursor: pointer;
}
.record-list,
.matrix-wrap {
  max-height: 52vh;
  overflow: auto;
}
@media (min-width: 760px) {
  .form-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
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
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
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
.legend span {
  display: inline-block;
  font-weight: 600;
  margin-right: 16px;
}
@media (min-width: 1210px) {
  .papers-page:has(.summary-row) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    column-gap: 16px;
    align-items: start;
  }
  .page-head,
  .glass-card:has(.trend) {
    grid-column: 1 / -1;
  }
  .glass-card {
    min-width: 0;
  }
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .extras .form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .papers-page:not(:has(.summary-row)) .form-actions {
    justify-content: flex-end;
  }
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
.unbound-r2 .matrix-wrap {
  border: 1px solid var(--ub-stroke);
  border-radius: 12px;
  max-width: 100%;
  overscroll-behavior-inline: contain;
}
.unbound-r2 .matrix {
  border-collapse: separate;
  border-spacing: 0;
}
.unbound-r2 .matrix :is(th, td) {
  border-color: var(--ub-stroke);
  padding: 12px 10px;
}
.unbound-r2 .matrix thead th,
.unbound-r2 .matrix tbody th {
  background: var(--ub-panel);
  color: var(--ink);
}
.unbound-r2 .matrix tbody th {
  position: sticky;
  left: 0;
  z-index: 1;
}
.matrix thead th:first-child {
  width: 94px;
  position: sticky;
  left: 0;
  z-index: 1;
}
.matrix thead th:not(:first-child) {
  min-width: 116px;
  overflow-wrap: anywhere;
}
.matrix-wrap {
  scroll-padding-inline-start: 94px;
}
.matrix td {
  scroll-margin-block: 100px;
}
.unbound-r2 .matrix td {
  cursor: pointer;
  transition: background 0.18s;
}
.unbound-r2 .matrix td.selected {
  outline: 2px solid var(--ub-blue);
  outline-offset: -2px;
}
.unbound-r2 .score {
  font-variant-numeric: tabular-nums;
}
.unbound-r2 .trend {
  width: 100%;
  height: auto;
}
.unbound-r2 .ub-trend-line {
  stroke-dasharray: 1;
  stroke-dashoffset: 0;
  animation: ub-trend-draw 0.7s ease-out both;
}
@keyframes ub-trend-draw {
  from {
    stroke-dashoffset: 1;
  }
  to {
    stroke-dashoffset: 0;
  }
}
@media (hover: hover) and (pointer: fine) {
  .unbound-r2 .matrix td:hover {
    background: #3478eb12;
  }
}
@media (min-width: 1210px) {
  .papers-page:has(.summary-row) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    column-gap: 16px;
    align-items: start;
  }
  .page-head,
  .glass-card:has(.trend) {
    grid-column: 1 / -1;
  }
  .glass-card {
    min-width: 0;
  }
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .extras .form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .papers-page:not(:has(.summary-row)) .form-actions {
    justify-content: flex-end;
  }
}
</style>

<style scoped>
.paper-points {
  margin-top: 16px;
}
.paper-points h3 {
  font-size: 15px;
  margin-bottom: 6px;
}
.paper-points span {
  display: inline-block;
  margin: 4px;
  background: #e9f6f3;
  color: #175952;
  padding: 5px 10px;
  border-radius: 10px;
}
.paper-feedback {
  display: block;
  color: var(--sub);
}
.record-list li {
  flex-wrap: wrap;
}
.record-list li > span {
  flex: 1 1 240px;
  min-width: 0;
}
.record-list,
.paper-points,
.glass-card h2 {
  overflow-wrap: anywhere;
}
.field {
  min-width: 0;
}
.empty-paper {
  border-radius: 14px;
  padding: 16px;
  color: #175952;
  background: #e9f6f3;
  line-height: 1.7;
}
@media (min-width: 1210px) {
  .papers-page:has(.summary-row) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    column-gap: 16px;
    align-items: start;
  }
  .page-head,
  .glass-card:has(.trend) {
    grid-column: 1 / -1;
  }
  .glass-card {
    min-width: 0;
  }
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .extras .form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .papers-page:not(:has(.summary-row)) .form-actions {
    justify-content: flex-end;
  }
}
</style>
