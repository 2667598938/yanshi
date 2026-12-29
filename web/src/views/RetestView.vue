<template>
  <div class="page retest-page unbound-r2">
    <header class="page-head">
      <h1>二刷 / 重测</h1>
      <p class="sub">已有一刷记录的套卷在这里进入二刷，对比两次分数，看进步。</p>
    </header>

    <section v-if="historyStatus === 'ready'" class="glass-card">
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
          <strong v-if="!subjectDeltas.length">暂无对比</strong>
          <strong v-for="{ subject, average } in subjectDeltas" :key="subject">
            {{ subject }} {{ average >= 0 ? '+' : '' }}{{ average.toFixed(1) }} 分
          </strong>
        </div>
      </div>
      <p class="hint">按科目计算平均变化，只统计同时有一刷和二刷分数的套卷。</p>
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
              <span v-if="g.second" class="delta" :class="deltaClass(g.delta)">
                {{ g.delta >= 0 ? '▲ +' : '▼ ' }}{{ g.delta.toFixed(1) }} 分
              </span>
            </div>
          </div>
          <div v-if="g.second" class="ub-compare" aria-label="同一套卷两次分数对比">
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
                  :disabled="busy"
                  v-model.number="retestScore"
                  type="number"
                  min="0"
                  max="1000"
                  step="0.5"
                  class="score-input"
                  placeholder="二刷分数"
                  aria-label="二刷分数"
                />
                <button
                  class="btn-primary"
                  :disabled="retestScore === null || retestScore === '' || busy"
                  @click="saveRetest(g)"
                >
                  保存二刷
                </button>
                <button class="btn-ghost" :disabled="busy" @click="editingKey = null">取消</button>
              </template>
              <button v-else class="btn-primary" :disabled="busy" @click="startRetest(g)">
                进入二刷
              </button>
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
import { ref, computed } from 'vue'
import { usePaperHistory } from '../composables/usePaperHistory'
import { useToast } from '../composables/useToast'

const { toast } = useToast()

const editingKey = ref(null)
const retestScore = ref(null)
const { records, historyStatus, busy, error, load, addScore, deleteScore } = usePaperHistory(() => {
  editingKey.value = null
  retestScore.value = null
})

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
const subjectDeltas = computed(() => {
  const totals = new Map()
  for (const { subject, delta } of groups.value) {
    if (delta === null) continue
    const stats = totals.get(subject) ?? { sum: 0, count: 0 }
    stats.sum += delta
    stats.count++
    totals.set(subject, stats)
  }
  return [...totals].map(([subject, { sum, count }]) => ({ subject, average: sum / count }))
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
  const score = retestScore.value
  if (!Number.isFinite(score) || score < 0 || score > 1000) {
    error.value = '分数须在 0 到 1000 之间'
    return
  }
  if (await addScore({ year: g.year, subject: g.subject, score, attempt: 2 })) {
    editingKey.value = null
    retestScore.value = null
    toast('二刷分数已记录')
  }
}

async function removeRetest(g) {
  if (await deleteScore(g.second.id)) toast('二刷已删除，可重新记录')
}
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
.summary-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.summary-item {
  min-width: 0;
  overflow-wrap: anywhere;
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
