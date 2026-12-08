<template>
  <div class="page cloze-page">
    <header class="page-head">
      <h1>挖空背诵</h1>
      <p class="sub">把要背的句子挖空，逐张揭示答案，自己考自己。</p>
    </header>

    <section class="glass-card form-card">
      <h2>新增卡片</h2>
      <label class="field">
        <span>挖空文本</span>
        <textarea
          v-model="form.front"
          rows="3"
          maxlength="5000"
          placeholder="例如：____ 是马克思主义中国化时代化的最新成果（答案处留空或写 ____）"
        ></textarea>
      </label>
      <label class="field">
        <span>答案</span>
        <input
          v-model="form.answer"
          type="text"
          maxlength="500"
          placeholder="例如：习近平新时代中国特色社会主义思想"
        />
      </label>
      <label class="field">
        <span>科目（可选）</span>
        <input
          v-model="form.subject"
          type="text"
          list="cloze-subjects"
          maxlength="100"
          placeholder="例如：政治"
        />
        <datalist id="cloze-subjects">
          <option v-for="name in subjectNames" :key="name" :value="name" />
        </datalist>
      </label>
      <div class="form-actions">
        <button class="btn-primary" :disabled="!canSubmit || busy" @click="addCard">
          新增卡片
        </button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </section>

    <section class="glass-card list-card">
      <div class="list-head">
        <h2>我的卡片（{{ cards.length }} 张）</h2>
        <div class="list-tools">
          <select v-model="filterSubject" aria-label="按科目筛选">
            <option value="">全部科目</option>
            <option v-for="name in subjectNames" :key="name" :value="name">{{ name }}</option>
          </select>
          <button class="btn-ghost" :disabled="!cards.length" @click="revealAll">全部揭示</button>
          <button v-if="revealed.size" class="btn-ghost" @click="hideAll">全部隐藏</button>
        </div>
      </div>

      <p v-if="loading" class="empty">加载中…</p>
      <p v-else-if="!filtered.length" class="empty">还没有挖空卡片，先新增一张开始背诵。</p>
      <ul v-else class="cloze-list">
        <li v-for="card in filtered" :key="card.id" class="cloze-item">
          <div class="cloze-front">{{ card.front }}</div>
          <div class="cloze-meta">
            <span v-if="card.subject" class="tag">{{ card.subject }}</span>
            <span class="answer" :class="{ hidden: !revealed.has(card.id) }">
              {{ revealed.has(card.id) ? card.answer : '答案已隐藏，点击揭示查看' }}
            </span>
          </div>
          <div class="cloze-actions">
            <button class="btn-ghost" @click="toggleReveal(card.id)">
              {{ revealed.has(card.id) ? '隐藏答案' : '揭示答案' }}
            </button>
            <button class="btn-danger" :disabled="busy" @click="removeCard(card)">删除</button>
          </div>
        </li>
      </ul>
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

const cards = ref([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const revealed = ref(new Set())
const filterSubject = ref('')
const form = ref({ front: '', answer: '', subject: '' })

const canSubmit = computed(() => form.value.front.trim() && form.value.answer.trim())
const filtered = computed(() =>
  filterSubject.value ? cards.value.filter((c) => c.subject === filterSubject.value) : cards.value,
)

async function load() {
  loading.value = true
  try {
    cards.value = await http.get('/v3/cloze-cards')
  } catch (e) {
    error.value = e.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function addCard() {
  if (!canSubmit.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/cloze-cards', {
      front: form.value.front.trim(),
      answer: form.value.answer.trim(),
      subject: form.value.subject.trim() || null,
    })
    cards.value.unshift(row)
    form.value = { front: '', answer: '', subject: '' }
    toast('卡片已新增')
  } catch (e) {
    error.value = e.message || '新增失败'
  } finally {
    busy.value = false
  }
}

async function removeCard(card) {
  busy.value = true
  try {
    await http.del(`/v3/cloze-cards/${card.id}`)
    cards.value = cards.value.filter((c) => c.id !== card.id)
    revealed.value.delete(card.id)
    toast('卡片已删除')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

function toggleReveal(id) {
  const next = new Set(revealed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  revealed.value = next
}
function revealAll() {
  revealed.value = new Set(cards.value.map((c) => c.id))
}
function hideAll() {
  revealed.value = new Set()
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
.field {
  display: block;
  margin-bottom: 12px;
}
.field > span {
  display: block;
  font-size: 13px;
  color: #475569;
  margin-bottom: 4px;
}
.field input,
.field textarea,
.list-tools select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #c7d2fe;
  border-radius: 10px;
  padding: 9px 12px;
  font-size: 14px;
  background: #fff;
  color: #1e293b;
}
.field input:focus,
.field textarea:focus,
.list-tools select:focus {
  outline: 2px solid #4f46e5;
  outline-offset: 0;
  border-color: #4f46e5;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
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
.btn-ghost {
  background: #eef2ff;
  color: #4f46e5;
  border: 1px solid #c7d2fe;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.btn-ghost:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-danger {
  background: #fff;
  color: #dc2626;
  border: 1px solid #fecaca;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.error {
  color: #dc2626;
  font-size: 13px;
  margin: 8px 0 0;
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
.list-tools {
  display: flex;
  gap: 8px;
  align-items: center;
}
.list-tools select {
  width: auto;
  padding: 6px 10px;
}
.empty {
  color: #94a3b8;
  font-size: 14px;
  text-align: center;
  padding: 24px 0;
  margin: 0;
}
.cloze-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.cloze-item {
  border: 1px solid #e0e7ff;
  border-radius: 12px;
  padding: 14px;
  background: #fff;
}
.cloze-front {
  font-size: 15px;
  line-height: 1.7;
  color: #1e293b;
  white-space: pre-wrap;
}
.cloze-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}
.tag {
  background: #eef2ff;
  color: #4f46e5;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}
.answer {
  font-size: 14px;
  color: #0f766e;
  font-weight: 600;
}
.answer.hidden {
  color: #94a3b8;
  font-weight: 400;
}
.cloze-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
</style>
