<template>
  <div class="page retest-page">
    <header class="page-head">
      <h1>二刷 / 重测</h1>
      <p class="sub">已有一刷记录的套卷在这里进入二刷，对比两次分数，看进步。</p>
    </header>

    <section class="glass-card">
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
      <p class="hint">平均变化只按同时有一刷、二刷分数的套卷算。</p>
    </section>

    <section class="glass-card">
      <p v-if="loading" class="empty">加载中…</p>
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
          <div class="retest-actions">
            <template v-if="!g.second">
              <template v-if="editingKey === g.key">
                <input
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
